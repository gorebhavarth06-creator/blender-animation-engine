"""Modular audio synchronization and MP4 export system for Blender 5.3.1+.

Uses Blender 5.3.1's Video Sequence Editor (`scene.sequence_editor.strips`)
and built-in FFmpeg output (`file_format = 'FFMPEG'`) to:
- Import WAV, MP3, and other Blender/FFmpeg-supported audio tracks.
- Convert timestamps, beat markers, and lyric cues into frame numbers.
- Validate audio duration against animation frame range.
- Animate volume and fade-in / fade-out curves without altering unrelated strips.
- Validate FFmpeg codec support strictly (no silent fallbacks) and export MP4.
"""

from __future__ import annotations

import json
import logging
import shutil
from pathlib import Path
from typing import Any

import bpy

logger = logging.getLogger("studio.audio_sync")
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("[%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_handler)
logger.setLevel(logging.INFO)

SUPPORTED_AUDIO_EXTENSIONS = {".wav", ".mp3", ".ogg", ".flac", ".aac", ".m4a"}


def _set_fcurve_interpolation(
    anim_data: bpy.types.AnimData | None,
    data_path: str,
    interpolation: str = "LINEAR",
) -> None:
    """Enforce keyframe interpolation on Blender 5.3.1 Slotted Actions."""
    if anim_data is None or anim_data.action is None:
        return
    action = anim_data.action
    slot = getattr(anim_data, "action_slot", None)
    if hasattr(action, "layers"):
        for layer in action.layers:
            for strip in layer.strips:
                if hasattr(strip, "channelbag") and slot is not None:
                    bag = strip.channelbag(slot)
                    if bag is None:
                        continue
                    for fcurve in bag.fcurves:
                        if fcurve.data_path == data_path or data_path in fcurve.data_path:
                            for kp in fcurve.keyframe_points:
                                kp.interpolation = interpolation


def time_to_frame(
    time_sec: float,
    fps: float,
    start_frame: int = 1,
    offset_seconds: float = 0.0,
) -> int:
    """Convert a timestamp (seconds) into a 1-based Blender frame index."""
    if fps <= 0:
        raise ValueError("fps must be > 0")
    return int(round((float(time_sec) + float(offset_seconds)) * float(fps))) + int(start_frame)


def frame_to_time(
    frame: int,
    fps: float,
    start_frame: int = 1,
    offset_seconds: float = 0.0,
) -> float:
    """Convert a Blender frame index back into seconds."""
    if fps <= 0:
        raise ValueError("fps must be > 0")
    return ((int(frame) - int(start_frame)) / float(fps)) - float(offset_seconds)


def beat_to_frame(
    beat_index: float,
    bpm: float,
    fps: float,
    start_frame: int = 1,
    offset_seconds: float = 0.0,
) -> int:
    """Convert a 0-based beat index at a given BPM into a Blender frame number."""
    if bpm <= 0:
        raise ValueError("bpm must be > 0")
    beat_sec = (float(beat_index) * 60.0) / float(bpm)
    return time_to_frame(beat_sec, fps=fps, start_frame=start_frame, offset_seconds=offset_seconds)


def extract_sync_markers(
    song_lyrics_cfg: dict[str, Any] | str | Path,
    fps: float,
    start_frame: int = 1,
    offset_seconds: float = 0.0,
) -> dict[str, Any]:
    """Convert beat_markers and timestamped lyrics from song_lyrics.json into frames."""
    if isinstance(song_lyrics_cfg, (str, Path)):
        with Path(song_lyrics_cfg).open("r", encoding="utf-8") as handle:
            cfg = json.load(handle)
    else:
        cfg = song_lyrics_cfg

    beats = [
        {
            "time": float(b["time"]),
            "frame": time_to_frame(b["time"], fps, start_frame, offset_seconds),
            "type": b.get("type", "beat"),
            "intensity": float(b.get("intensity", 1.0)),
        }
        for b in cfg.get("beat_markers", [])
    ]

    lyrics = []
    for item in cfg.get("lyrics", []):
        emphasis = [
            {
                "word": ew["word"],
                "time": float(ew["time"]),
                "frame": time_to_frame(ew["time"], fps, start_frame, offset_seconds),
            }
            for ew in item.get("emphasis_words", [])
        ]
        lyrics.append(
            {
                "lyric_id": item["lyric_id"],
                "text": item["text"],
                "start_frame": time_to_frame(item["start_time"], fps, start_frame, offset_seconds),
                "end_frame": time_to_frame(item["end_time"], fps, start_frame, offset_seconds),
                "emotion": item.get("emotion", "neutral"),
                "emphasis_words": emphasis,
            }
        )

    return {"beats": beats, "lyrics": lyrics}


def import_audio_strip(
    scene: bpy.types.Scene,
    audio_path: str | Path,
    name: str = "Studio_Audio",
    channel: int = 1,
    start_frame: int = 1,
    offset_seconds: float = 0.0,
    volume: float = 1.0,
    replace_named: bool = False,
) -> bpy.types.Strip:
    """Import an audio file into the scene's VSE (`scene.sequence_editor.strips`)."""
    fpath = Path(audio_path)
    if not fpath.is_file():
        raise FileNotFoundError(f"Audio file not found: {fpath}")
    if fpath.suffix.lower() not in SUPPORTED_AUDIO_EXTENSIONS:
        raise ValueError(
            f"Unsupported audio extension '{fpath.suffix}'. Supported: {sorted(SUPPORTED_AUDIO_EXTENSIONS)}"
        )

    se = scene.sequence_editor or scene.sequence_editor_create()
    existing = se.strips.get(name)
    if existing is not None:
        if not replace_named:
            raise RuntimeError(
                f"Audio strip '{name}' already exists in scene '{scene.name}'. Pass replace_named=True to replace."
            )
        se.strips.remove(existing)

    fps = float(scene.render.fps) / float(scene.render.fps_base or 1.0)
    offset_frames = int(round(float(offset_seconds) * fps))
    strip_start = int(start_frame) + offset_frames

    strip = se.strips.new_sound(
        name=name,
        filepath=str(fpath),
        channel=int(channel),
        frame_start=strip_start,
    )
    strip.volume = float(volume)
    logger.info(
        "Imported audio strip '%s' (%s) at frame %d, duration=%d frames, channel=%d",
        strip.name,
        fpath.name,
        strip.frame_start,
        strip.frame_final_duration,
        strip.channel,
    )
    return strip


def animate_audio_fades(
    scene: bpy.types.Scene,
    strip: bpy.types.Strip,
    fade_in_frames: int = 0,
    fade_out_frames: int = 0,
    base_volume: float = 1.0,
    fade_in_start: int | None = None,
    fade_out_end: int | None = None,
) -> None:
    """Keyframe audio volume fade-in and fade-out on a VSE SoundStrip."""
    start_f = int(fade_in_start if fade_in_start is not None else strip.frame_final_start)
    end_f = int(fade_out_end if fade_out_end is not None else strip.frame_final_end)
    vol = float(base_volume)

    if fade_in_frames > 0:
        strip.volume = 0.0
        strip.keyframe_insert(data_path="volume", frame=start_f)
        strip.volume = vol
        strip.keyframe_insert(data_path="volume", frame=start_f + int(fade_in_frames))
    else:
        strip.volume = vol
        strip.keyframe_insert(data_path="volume", frame=start_f)

    if fade_out_frames > 0:
        fo_start = max(start_f, end_f - int(fade_out_frames))
        strip.volume = vol
        strip.keyframe_insert(data_path="volume", frame=fo_start)
        strip.volume = 0.0
        strip.keyframe_insert(data_path="volume", frame=end_f)

    if scene.animation_data is not None:
        _set_fcurve_interpolation(scene.animation_data, f'sequence_editor.strips_all["{strip.name}"].volume', "LINEAR")

    logger.info(
        "Keyframed audio fades on '%s' (fade_in=%d, fade_out=%d, vol=%.2f)",
        strip.name,
        fade_in_frames,
        fade_out_frames,
        vol,
    )


def validate_audio_duration(
    strip: bpy.types.Strip,
    anim_start_frame: int,
    anim_end_frame: int,
    fps: float,
) -> dict[str, Any]:
    """Compare audio strip duration against the animation frame range."""
    if fps <= 0:
        raise ValueError("fps must be > 0")
    anim_frames = int(anim_end_frame) - int(anim_start_frame) + 1
    audio_frames = int(strip.frame_final_duration)
    delta_frames = audio_frames - anim_frames

    status = "exact_match"
    if delta_frames < 0:
        status = "audio_shorter_than_animation"
        logger.warning("Audio (%d frames) is shorter than animation (%d frames) by %d frames", audio_frames, anim_frames, abs(delta_frames))
    elif delta_frames > 0:
        status = "audio_longer_than_animation"
        logger.info("Audio (%d frames) extends %d frames beyond animation (%d frames)", audio_frames, delta_frames, anim_frames)

    return {
        "audio_frames": audio_frames,
        "animation_frames": anim_frames,
        "audio_seconds": round(audio_frames / float(fps), 3),
        "animation_seconds": round(anim_frames / float(fps), 3),
        "delta_frames": delta_frames,
        "status": status,
    }


def detect_ffmpeg_capabilities(scene: bpy.types.Scene | None = None) -> dict[str, Any]:
    """Inspect Blender's built-in FFmpeg codecs and system FFmpeg/FFprobe availability."""
    sc = scene or bpy.context.scene
    file_formats = [i.identifier for i in sc.render.image_settings.bl_rna.properties["file_format"].enum_items]
    ff = sc.render.ffmpeg
    return {
        "blender_ffmpeg_supported": "FFMPEG" in file_formats,
        "containers": [i.identifier for i in ff.bl_rna.properties["format"].enum_items],
        "video_codecs": [i.identifier for i in ff.bl_rna.properties["codec"].enum_items],
        "audio_codecs": [i.identifier for i in ff.bl_rna.properties["audio_codec"].enum_items],
        "system_ffmpeg": shutil.which("ffmpeg"),
        "system_ffprobe": shutil.which("ffprobe"),
    }


def configure_mp4_export(
    scene: bpy.types.Scene,
    output_path: str | Path,
    container: str = "MPEG4",
    video_codec: str = "H264",
    audio_codec: str = "AAC",
    audio_bitrate_kbps: int = 192,
    crf: str = "HIGH",
    overwrite: bool = False,
) -> Path:
    """Strictly validate and configure FFmpeg MP4 export (no silent codec fallbacks)."""
    out_path = Path(output_path)
    if out_path.exists() and not overwrite:
        raise FileExistsError(f"Output file already exists: {out_path}. Pass overwrite=True to replace.")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    caps = detect_ffmpeg_capabilities(scene)
    if not caps["blender_ffmpeg_supported"]:
        raise RuntimeError("FFMPEG file_format is not supported in this Blender build")
    if container not in caps["containers"]:
        raise ValueError(f"Unsupported container '{container}'. Available: {caps['containers']}")
    if video_codec not in caps["video_codecs"]:
        raise ValueError(f"Unsupported video codec '{video_codec}'. Available: {caps['video_codecs']}")
    if audio_codec not in caps["audio_codecs"]:
        raise ValueError(f"Unsupported audio codec '{audio_codec}'. Available: {caps['audio_codecs']}")

    scene.render.filepath = str(out_path)
    img_settings = scene.render.image_settings
    if hasattr(img_settings, "media_type"):
        img_settings.media_type = "VIDEO"
    img_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = container
    scene.render.ffmpeg.codec = video_codec
    scene.render.ffmpeg.constant_rate_factor = crf
    scene.render.ffmpeg.audio_codec = audio_codec
    scene.render.ffmpeg.audio_bitrate = int(audio_bitrate_kbps)

    logger.info(
        "Configured export '%s' (%s / %s + %s @ %d kbps)",
        out_path,
        container,
        video_codec,
        audio_codec,
        audio_bitrate_kbps,
    )
    return out_path


def export_video(
    scene: bpy.types.Scene,
    output_path: str | Path,
    frame_start: int | None = None,
    frame_end: int | None = None,
    overwrite: bool = False,
    **export_kwargs: Any,
) -> Path:
    """Configure FFmpeg settings and render the scene animation with audio to MP4."""
    out_path = configure_mp4_export(scene, output_path, overwrite=overwrite, **export_kwargs)
    if frame_start is not None:
        scene.frame_start = int(frame_start)
    if frame_end is not None:
        scene.frame_end = int(frame_end)

    with bpy.context.temp_override(scene=scene):
        bpy.ops.render.render(animation=True)

    if not out_path.is_file() or out_path.stat().st_size == 0:
        raise RuntimeError(f"Export failed or produced empty file: {out_path}")

    logger.info("Exported video '%s' (%d bytes)", out_path, out_path.stat().st_size)
    return out_path
