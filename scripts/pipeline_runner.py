"""Pipeline orchestrator for Autonomous Animation Studio (Blender 5.3.1+).

Coordinates the five core engine modules in dependency order:
1. scene_builder (scene, collections, camera, image planes, camera keyframes)
2. gp_boil_rig (Grease Pencil lighting, line boil, build reveals, pose swaps)
3. kinetic_text (kinetic typography & fades)
4. compositor_presets (Kinetic Night or Retro Dither compositor)
5. audio_sync (sync markers, VSE audio strip, fades, MP4 export)
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import bpy

import audio_sync
import compositor_presets
import gp_boil_rig
import kinetic_text
import scene_builder

logger = logging.getLogger("studio.pipeline_runner")
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("[%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_handler)
logger.setLevel(logging.INFO)


def _resolve_path(raw_path: str | Path, base_dir: Path) -> Path:
    p = Path(raw_path)
    return p if p.is_absolute() else (base_dir / p)


def validate_project_inputs(
    project_config_path: str | Path,
    base_dir: str | Path | None = None,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Validate project.json and all required downstream configs/files before execution."""
    proj_path = Path(project_config_path)
    proj_cfg = scene_builder.load_json(proj_path)
    root_dir = Path(base_dir) if base_dir else proj_path.parent.parent

    style_profile = proj_cfg.get("style_profile")
    if style_profile not in ("kinetic_night", "retro_dither"):
        raise ValueError(f"Unsupported style_profile '{style_profile}' in {proj_path}")

    paths_cfg = proj_cfg.get("paths", {})
    required_keys = ("audio_file", "song_lyrics", "animation_instructions", "render_settings", "final_export")
    missing_keys = [k for k in required_keys if not paths_cfg.get(k)]
    if missing_keys:
        raise ValueError(f"Missing required paths keys in {proj_path}: {missing_keys}")

    resolved = {
        "project": proj_path,
        "audio_file": _resolve_path(paths_cfg["audio_file"], root_dir),
        "song_lyrics": _resolve_path(paths_cfg["song_lyrics"], root_dir),
        "animation_instructions": _resolve_path(paths_cfg["animation_instructions"], root_dir),
        "render_settings": _resolve_path(paths_cfg["render_settings"], root_dir),
        "final_export": _resolve_path(paths_cfg["final_export"], root_dir),
        "assets_manifest": _resolve_path(paths_cfg["assets_manifest"], root_dir) if paths_cfg.get("assets_manifest") else None,
    }

    for key in ("audio_file", "song_lyrics", "animation_instructions", "render_settings"):
        if not resolved[key].is_file():
            raise FileNotFoundError(f"Required input '{key}' not found: {resolved[key]}")

    if resolved["final_export"].exists() and not overwrite:
        raise FileExistsError(
            f"Final output already exists: {resolved['final_export']}. Pass overwrite=True to replace."
        )

    return {
        "root_dir": root_dir,
        "project_cfg": proj_cfg,
        "style_profile": style_profile,
        "paths": resolved,
    }


def run_pipeline(
    project_config_path: str | Path,
    base_dir: str | Path | None = None,
    scene_name: str | None = None,
    root_collection_name: str | None = None,
    target_objects: dict[str, bpy.types.Object] | None = None,
    pose_object_map: dict[str, bpy.types.Object] | None = None,
    gp_layer_map: dict[str, str] | None = None,
    gp_layer_maps: dict[str, dict[str, str]] | None = None,
    audio_offset_seconds: float = 0.0,
    fade_in_frames: int = 0,
    fade_out_frames: int = 0,
    overwrite: bool = False,
    export_mp4: bool = True,
) -> dict[str, Any]:
    """Execute the full 5-stage 2D animation pipeline in dependency order."""
    ctx = validate_project_inputs(project_config_path, base_dir=base_dir, overwrite=overwrite)
    paths = ctx["paths"]
    proj_cfg = ctx["project_cfg"]
    style = ctx["style_profile"]
    root_dir = ctx["root_dir"]

    anim_cfg = scene_builder.load_json(paths["animation_instructions"])
    render_cfg = scene_builder.load_json(paths["render_settings"])
    lyrics_cfg = scene_builder.load_json(paths["song_lyrics"])
    assets_cfg = scene_builder.load_json(paths["assets_manifest"]) if (paths["assets_manifest"] and paths["assets_manifest"].is_file()) else {}

    # Stage 1: Scene Builder (scene, collections, camera, image planes, camera keyframes)
    try:
        sb_res = scene_builder.build_scene_from_configs(
            project_config_path=paths["project"],
            render_settings_path=paths["render_settings"],
            scene_name=scene_name,
            root_collection_name=root_collection_name,
            set_active_camera=True,
        )
        scene = bpy.data.scenes[sb_res["scene"]]
        cols = {k: bpy.data.collections[v] for k, v in sb_res["collections"].items()}
        cam_obj = bpy.data.objects[sb_res["camera"]]

        # Import image_plane assets declared in animation_instructions + asset_specs
        asset_lookup = {a["asset_id"]: a for a in assets_cfg.get("assets", [])}
        objs = dict(target_objects or {})
        for shot in anim_cfg.get("shots", []):
            for layer_spec in shot.get("layers", []):
                aid = layer_spec.get("asset_id")
                if aid in objs or layer_spec.get("import_mode") != "image_plane":
                    continue
                if aid in asset_lookup:
                    a_spec = asset_lookup[aid]
                    cat = a_spec.get("category", "prop")
                    col_key = {"background": "Background", "character": "Characters", "prop": "Props"}.get(cat, "Props")
                    img_abs = _resolve_path(a_spec["file_path"], root_dir)
                    plane = scene_builder.import_transparent_png_plane(
                        image_path=img_abs,
                        collection=cols[col_key],
                        name=aid,
                        height_units=float(layer_spec.get("height_units", 5.625)),
                        depth_offset=float(layer_spec.get("z_depth", 0.0)),
                        interpolation="Closest" if style == "retro_dither" else "Linear",
                    )
                    objs[aid] = plane

        cam_kfs = scene_builder.animate_camera_from_instructions(cam_obj, anim_cfg)
    except Exception as exc:
        logger.error("Stage 1 (scene_builder) failed: %s", exc)
        raise

    # Stage 2: Grease Pencil Boil & Pose Rig
    try:
        gp_res = gp_boil_rig.rig_from_animation_instructions(
            anim_cfg,
            scene=scene,
            target_objects=objs,
            pose_object_map=pose_object_map,
            gp_layer_map=gp_layer_map,
            gp_layer_maps=gp_layer_maps,
        )
    except Exception as exc:
        logger.error("Stage 2 (gp_boil_rig) failed: %s", exc)
        raise

    # Stage 3: Kinetic Typography
    try:
        text_objs = kinetic_text.build_typography_from_instructions(
            anim_cfg,
            typography_collection=cols["Typography"],
            base_dir=root_dir,
            scene=scene,
            axis_mode="XZ",
        )
    except Exception as exc:
        logger.error("Stage 3 (kinetic_text) failed: %s", exc)
        raise

    # Stage 4: Compositor Preset
    try:
        comp_group = compositor_presets.apply_compositor_preset(
            scene,
            style_profile=style,
            render_settings=render_cfg,
            replace_existing=True,
        )
    except Exception as exc:
        logger.error("Stage 4 (compositor_presets) failed: %s", exc)
        raise

    # Stage 5: Audio Sync & Final Export
    try:
        fps = float(scene.render.fps)
        markers = audio_sync.extract_sync_markers(lyrics_cfg, fps=fps, start_frame=scene.frame_start, offset_seconds=audio_offset_seconds)
        strip = audio_sync.import_audio_strip(
            scene,
            paths["audio_file"],
            name=f"{proj_cfg.get('project_id', 'Studio')}_Audio",
            channel=1,
            start_frame=scene.frame_start,
            offset_seconds=audio_offset_seconds,
            replace_named=True,
        )
        dur_report = audio_sync.validate_audio_duration(strip, scene.frame_start, scene.frame_end, fps=fps)
        if fade_in_frames > 0 or fade_out_frames > 0:
            audio_sync.animate_audio_fades(scene, strip, fade_in_frames=fade_in_frames, fade_out_frames=fade_out_frames)

        exported_path = None
        if export_mp4:
            exp_cfg = render_cfg.get("export", {})
            exported_path = audio_sync.export_video(
                scene,
                paths["final_export"],
                frame_start=scene.frame_start,
                frame_end=scene.frame_end,
                overwrite=overwrite,
                container=exp_cfg.get("container", "MPEG4"),
                video_codec=exp_cfg.get("video_codec", "H264"),
                audio_codec=exp_cfg.get("audio_codec", "AAC"),
                audio_bitrate_kbps=int(exp_cfg.get("audio_bitrate_kbps", 192)),
            )
    except Exception as exc:
        logger.error("Stage 5 (audio_sync) failed: %s", exc)
        raise

    summary = {
        "scene": scene.name,
        "style_profile": style,
        "camera_keyframes": cam_kfs,
        "gp_rig": gp_res,
        "typography_count": len(text_objs),
        "compositor": comp_group.name,
        "sync_markers_count": len(markers["lyrics"]),
        "duration_validation": dur_report,
        "exported_mp4": str(exported_path) if exported_path else None,
    }
    logger.info("Pipeline complete: %s", summary)
    return summary
