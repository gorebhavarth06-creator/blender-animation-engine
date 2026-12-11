"""Modular kinetic typography system for Blender 5.3.1+ (2D Animation Studio).

Supports:
- Creating and styling FONT text objects inside the Typography collection.
- Custom fonts (.ttf/.otf), alignment, size, 2D screen-space rotation, and color.
- Keyframed animations: fade, move (with optional organic imperfection), scale,
  rotation, character-by-character reveal, and word-by-word reveal.
- Blender 5.3.1 Slotted Actions with configurable BEZIER, LINEAR, or CONSTANT
  interpolation.
- Reusable presets and JSON-driven animation_instructions.json integration.
"""

from __future__ import annotations

import json
import logging
import math
import random
from pathlib import Path
from typing import Any

import bpy

logger = logging.getLogger("studio.kinetic_text")
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("[%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_handler)
logger.setLevel(logging.INFO)

VALID_ALIGN_X = {"LEFT", "CENTER", "RIGHT", "JUSTIFY", "FLUSH"}
VALID_ALIGN_Y = {"TOP", "TOP_BASELINE", "CENTER", "BOTTOM_BASELINE", "BOTTOM"}
VALID_INTERPOLATIONS = {"CONSTANT", "LINEAR", "BEZIER"}

TEXT_PRESETS: dict[str, dict[str, Any]] = {
    "kinetic_night_drift": {
        "interpolation": "BEZIER",
        "fade_frames": 10,
        "move_offset": (-1.2, 0.0, -0.3),
        "scale_start": 0.92,
        "tilt_start_deg": -3.0,
        "tilt_end_deg": 1.5,
        "imperfection": 0.04,
    },
    "kinetic_night_slam": {
        "interpolation": "BEZIER",
        "fade_frames": 5,
        "move_offset": (0.0, 0.0, 0.4),
        "scale_start": 1.35,
        "tilt_start_deg": 4.0,
        "tilt_end_deg": 0.0,
        "imperfection": 0.02,
    },
    "retro_type_char": {
        "interpolation": "CONSTANT",
        "mode": "char_reveal",
        "step_frames": 2,
    },
    "retro_type_word": {
        "interpolation": "CONSTANT",
        "mode": "word_reveal",
        "step_frames": 6,
    },
}


def _set_fcurve_interpolation(
    anim_data: bpy.types.AnimData | None,
    data_path: str,
    interpolation: str = "BEZIER",
) -> None:
    """Enforce keyframe interpolation on Blender 5.3.1 Slotted Actions."""
    if interpolation not in VALID_INTERPOLATIONS:
        raise ValueError(f"Invalid interpolation '{interpolation}'; expected {sorted(VALID_INTERPOLATIONS)}")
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


def create_text_material(
    name: str,
    color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
    opacity: float = 1.0,
) -> bpy.types.Material:
    """Create a shadeless Emission + Transparent BSDF material with keyframeable opacity."""
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    emit = nt.nodes.new("ShaderNodeEmission")
    emit.inputs["Color"].default_value = tuple(color)
    emit.inputs["Strength"].default_value = 1.0
    emit.location = (-120, 100)

    trans = nt.nodes.new("ShaderNodeBsdfTransparent")
    trans.location = (-120, -100)

    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.name = "OpacityMix"
    mix.inputs["Factor"].default_value = float(max(0.0, min(1.0, opacity)))
    mix.location = (140, 0)

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (360, 0)

    nt.links.new(trans.outputs["BSDF"], mix.inputs[1])
    nt.links.new(emit.outputs["Emission"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    return mat


def _base_rotation_euler(tilt_deg: float, axis_mode: str) -> tuple[float, float, float]:
    """Convert 2D screen tilt (degrees) into Euler rotation for XZ or XY plane."""
    mode = axis_mode.upper()
    if mode == "XZ":
        return (math.radians(90.0), math.radians(tilt_deg), 0.0)
    if mode == "XY":
        return (0.0, 0.0, math.radians(tilt_deg))
    raise ValueError(f"Unsupported axis_mode '{axis_mode}'; use 'XZ' or 'XY'")


def create_text_object(
    name: str,
    text: str,
    collection: bpy.types.Collection,
    font_path: str | Path | None = None,
    size: float = 0.8,
    location: tuple[float, float, float] = (0.0, 0.0, 0.0),
    rotation_deg: float = 0.0,
    align_x: str = "CENTER",
    align_y: str = "CENTER",
    color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
    opacity: float = 1.0,
    axis_mode: str = "XZ",
) -> bpy.types.Object:
    """Create a FONT object inside the target collection (e.g. Typography)."""
    if align_x not in VALID_ALIGN_X:
        raise ValueError(f"Invalid align_x '{align_x}'; expected {sorted(VALID_ALIGN_X)}")
    if align_y not in VALID_ALIGN_Y:
        raise ValueError(f"Invalid align_y '{align_y}'; expected {sorted(VALID_ALIGN_Y)}")

    curve = bpy.data.curves.new(name=f"{name}_Data", type="FONT")
    curve.body = str(text)
    curve.size = float(size)
    curve.align_x = align_x
    curve.align_y = align_y

    if font_path:
        fpath = Path(font_path)
        if not fpath.is_file():
            raise FileNotFoundError(f"Font file not found: {fpath}")
        curve.font = bpy.data.fonts.load(str(fpath), check_existing=True)

    mat = create_text_material(f"{name}_Mat", color=color, opacity=opacity)
    curve.materials.append(mat)

    obj = bpy.data.objects.new(name, curve)
    obj.location = location
    obj.rotation_euler = _base_rotation_euler(rotation_deg, axis_mode)
    collection.objects.link(obj)

    logger.info("Created text object '%s' ('%s') in '%s'", obj.name, text, collection.name)
    return obj


def animate_fade(
    text_obj: bpy.types.Object,
    start_frame: int,
    end_frame: int,
    start_opacity: float = 0.0,
    end_opacity: float = 1.0,
    interpolation: str = "BEZIER",
) -> None:
    """Animate material opacity via the OpacityMix shader node."""
    if text_obj.type != "FONT" or not text_obj.data.materials:
        raise TypeError("animate_fade requires a FONT object with a text material")
    mat = text_obj.data.materials[0]
    mix = mat.node_tree.nodes.get("OpacityMix")
    if mix is None:
        raise ValueError(f"Material '{mat.name}' missing 'OpacityMix' node")

    fac = mix.inputs["Factor"]
    fac.default_value = float(start_opacity)
    fac.keyframe_insert(data_path="default_value", frame=int(start_frame))
    fac.default_value = float(end_opacity)
    fac.keyframe_insert(data_path="default_value", frame=int(end_frame))
    _set_fcurve_interpolation(mat.node_tree.animation_data, "default_value", interpolation)


def animate_move(
    text_obj: bpy.types.Object,
    start_frame: int,
    end_frame: int,
    start_loc: tuple[float, float, float],
    end_loc: tuple[float, float, float],
    interpolation: str = "BEZIER",
    imperfection: float = 0.0,
    seed: int = 1,
) -> None:
    """Animate object location with optional subtle organic midpoint drift."""
    s_f, e_f = int(start_frame), int(end_frame)
    text_obj.location = start_loc
    text_obj.keyframe_insert(data_path="location", frame=s_f)

    if imperfection > 0.0 and (e_f - s_f) >= 4 and interpolation != "CONSTANT":
        rng = random.Random(seed)
        mid_f = (s_f + e_f) // 2
        mid_loc = (
            (start_loc[0] + end_loc[0]) * 0.5 + rng.uniform(-imperfection, imperfection),
            (start_loc[1] + end_loc[1]) * 0.5,
            (start_loc[2] + end_loc[2]) * 0.5 + rng.uniform(-imperfection, imperfection),
        )
        text_obj.location = mid_loc
        text_obj.keyframe_insert(data_path="location", frame=mid_f)

    text_obj.location = end_loc
    text_obj.keyframe_insert(data_path="location", frame=e_f)
    _set_fcurve_interpolation(text_obj.animation_data, "location", interpolation)


def animate_scale(
    text_obj: bpy.types.Object,
    start_frame: int,
    end_frame: int,
    start_scale: float = 0.8,
    end_scale: float = 1.0,
    interpolation: str = "BEZIER",
) -> None:
    """Animate uniform object scale."""
    text_obj.scale = (start_scale, start_scale, start_scale)
    text_obj.keyframe_insert(data_path="scale", frame=int(start_frame))
    text_obj.scale = (end_scale, end_scale, end_scale)
    text_obj.keyframe_insert(data_path="scale", frame=int(end_frame))
    _set_fcurve_interpolation(text_obj.animation_data, "scale", interpolation)


def animate_rotation(
    text_obj: bpy.types.Object,
    start_frame: int,
    end_frame: int,
    start_deg: float = 0.0,
    end_deg: float = 0.0,
    axis_mode: str = "XZ",
    interpolation: str = "BEZIER",
) -> None:
    """Animate 2D screen-space tilt rotation."""
    text_obj.rotation_euler = _base_rotation_euler(start_deg, axis_mode)
    text_obj.keyframe_insert(data_path="rotation_euler", frame=int(start_frame))
    text_obj.rotation_euler = _base_rotation_euler(end_deg, axis_mode)
    text_obj.keyframe_insert(data_path="rotation_euler", frame=int(end_frame))
    _set_fcurve_interpolation(text_obj.animation_data, "rotation_euler", interpolation)


def _animate_progressive_slices(
    name: str,
    slices: list[str],
    collection: bpy.types.Collection,
    start_frame: int,
    step_frames: int,
    font_path: str | Path | None = None,
    size: float = 0.8,
    location: tuple[float, float, float] = (0.0, 0.0, 0.0),
    rotation_deg: float = 0.0,
    align_x: str = "LEFT",
    align_y: str = "CENTER",
    color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
    axis_mode: str = "XZ",
) -> bpy.types.Object:
    """Create progressive FONT slice objects switched with CONSTANT visibility."""
    if not slices:
        raise ValueError("slices must be non-empty")
    if step_frames < 1:
        raise ValueError("step_frames must be >= 1")

    root = bpy.data.objects.new(name, None)
    root.location = location
    collection.objects.link(root)

    slice_objs: list[bpy.types.Object] = []
    for idx, text_slice in enumerate(slices):
        s_obj = create_text_object(
            name=f"{name}_step_{idx:02d}",
            text=text_slice,
            collection=collection,
            font_path=font_path,
            size=size,
            location=(0.0, 0.0, 0.0),
            rotation_deg=rotation_deg,
            align_x=align_x,
            align_y=align_y,
            color=color,
            opacity=1.0,
            axis_mode=axis_mode,
        )
        s_obj.parent = root
        slice_objs.append(s_obj)

    for step_idx, active_obj in enumerate(slice_objs):
        frame = int(start_frame + step_idx * step_frames)
        for obj in slice_objs:
            hidden = obj != active_obj
            obj.hide_viewport = hidden
            obj.hide_render = hidden
            obj.keyframe_insert(data_path="hide_viewport", frame=frame)
            obj.keyframe_insert(data_path="hide_render", frame=frame)
            _set_fcurve_interpolation(obj.animation_data, "hide_viewport", "CONSTANT")
            _set_fcurve_interpolation(obj.animation_data, "hide_render", "CONSTANT")

    logger.info("Created %d progressive reveal steps for '%s' starting frame %d", len(slices), name, start_frame)
    return root


def animate_char_reveal(
    name: str,
    text: str,
    collection: bpy.types.Collection,
    start_frame: int,
    step_frames: int = 2,
    **text_kwargs: Any,
) -> bpy.types.Object:
    """Reveal text character-by-character using discrete CONSTANT steps."""
    if not text:
        raise ValueError("text must be non-empty")
    slices = [text[:i] for i in range(1, len(text) + 1) if text[i - 1] != " " or i == len(text)]
    if not slices:
        slices = [text]
    return _animate_progressive_slices(name, slices, collection, start_frame, step_frames, **text_kwargs)


def animate_word_reveal(
    name: str,
    text: str,
    collection: bpy.types.Collection,
    start_frame: int,
    step_frames: int = 6,
    **text_kwargs: Any,
) -> bpy.types.Object:
    """Reveal text word-by-word using discrete CONSTANT steps."""
    words = text.split()
    if not words:
        raise ValueError("text must contain at least one word")
    slices = [" ".join(words[: i + 1]) for i in range(len(words))]
    return _animate_progressive_slices(name, slices, collection, start_frame, step_frames, **text_kwargs)


def apply_text_preset(
    name: str,
    text: str,
    collection: bpy.types.Collection,
    preset_name: str,
    start_frame: int,
    end_frame: int | None = None,
    target_location: tuple[float, float, float] = (0.0, 0.0, 0.0),
    fade_out_frames: int = 0,
    **text_kwargs: Any,
) -> bpy.types.Object:
    """Create and animate a text object using a named preset."""
    if preset_name not in TEXT_PRESETS:
        raise ValueError(f"Unknown preset '{preset_name}'; available: {sorted(TEXT_PRESETS)}")
    p = TEXT_PRESETS[preset_name]

    if p.get("mode") == "char_reveal":
        return animate_char_reveal(
            name, text, collection, start_frame=start_frame,
            step_frames=p.get("step_frames", 2), location=target_location, **text_kwargs,
        )
    if p.get("mode") == "word_reveal":
        return animate_word_reveal(
            name, text, collection, start_frame=start_frame,
            step_frames=p.get("step_frames", 6), location=target_location, **text_kwargs,
        )

    e_frame = end_frame if end_frame is not None else start_frame + 24
    interp = p.get("interpolation", "BEZIER")
    obj = create_text_object(
        name=name, text=text, collection=collection,
        location=target_location, **text_kwargs,
    )
    fade_end = min(e_frame, start_frame + p.get("fade_frames", 8))
    animate_fade(obj, start_frame, fade_end, 0.0, 1.0, interpolation=interp)

    if fade_out_frames and int(fade_out_frames) > 0:
        fo_start = max(fade_end + 1, e_frame - int(fade_out_frames))
        if fo_start < e_frame:
            animate_fade(obj, fo_start, e_frame, 1.0, 0.0, interpolation=interp)

    off = p.get("move_offset", (0.0, 0.0, 0.0))
    start_loc = (target_location[0] + off[0], target_location[1] + off[1], target_location[2] + off[2])
    animate_move(obj, start_frame, e_frame, start_loc, target_location, interpolation=interp, imperfection=p.get("imperfection", 0.0))
    animate_scale(obj, start_frame, fade_end, p.get("scale_start", 1.0), 1.0, interpolation=interp)
    animate_rotation(obj, start_frame, e_frame, p.get("tilt_start_deg", 0.0), p.get("tilt_end_deg", 0.0), interpolation=interp)
    return obj


def build_typography_from_instructions(
    instructions: dict[str, Any] | str | Path,
    typography_collection: bpy.types.Collection,
    base_dir: str | Path | None = None,
    scene: bpy.types.Scene | None = None,
    axis_mode: str = "XZ",
) -> list[bpy.types.Object]:
    """Create and animate typography objects from animation_instructions.json."""
    if isinstance(instructions, (str, Path)):
        inst_path = Path(instructions)
        with inst_path.open("r", encoding="utf-8") as handle:
            cfg = json.load(handle)
        root_dir = Path(base_dir) if base_dir else inst_path.parent.parent
    else:
        cfg = instructions
        root_dir = Path(base_dir) if base_dir else Path.cwd()

    target_scene = scene or bpy.context.scene
    sc_cfg = cfg.get("scene_settings", {})
    if "fps" in sc_cfg:
        target_scene.render.fps = int(sc_cfg["fps"])

    created: list[bpy.types.Object] = []
    for shot in cfg.get("shots", []):
        for idx, anim in enumerate(shot.get("typography_animations", [])):
            lyric_id = anim.get("lyric_id", f"T{idx:02d}")
            obj_name = f"{shot['shot_id']}_{lyric_id}"
            font_rel = anim.get("font_asset")
            font_abs = (root_dir / font_rel) if font_rel else None
            if font_abs is not None and not font_abs.is_file():
                logger.warning("Font '%s' not found; falling back to Blender default font", font_abs)
                font_abs = None

            preset = anim.get("preset")
            if preset:
                obj = apply_text_preset(
                    name=obj_name,
                    text=anim["text"],
                    collection=typography_collection,
                    preset_name=preset,
                    start_frame=int(anim["start_frame"]),
                    end_frame=int(anim["end_frame"]),
                    target_location=tuple(anim.get("location", (0.0, 0.0, 0.0))),
                    fade_out_frames=int(anim.get("fade_out_frames", 0)),
                    font_path=font_abs,
                    size=float(anim.get("size", 0.7)),
                    color=tuple(anim.get("color", (1.0, 1.0, 1.0, 1.0))),
                    axis_mode=axis_mode,
                )
                created.append(obj)
                continue

            obj = create_text_object(
                name=obj_name,
                text=anim["text"],
                collection=typography_collection,
                font_path=font_abs,
                size=float(anim.get("size", 0.7)),
                color=tuple(anim.get("color", (1.0, 1.0, 1.0, 1.0))),
                axis_mode=axis_mode,
            )
            interp = anim.get("interpolation", "BEZIER")
            mat = obj.data.materials[0]
            mix = mat.node_tree.nodes.get("OpacityMix")

            for tf in anim.get("transforms", []):
                fr = int(tf["frame"])
                if "position" in tf:
                    pos = tf["position"]
                    obj.location = (float(pos[0]), 0.0, float(pos[1])) if len(pos) == 2 else tuple(float(v) for v in pos)
                    obj.keyframe_insert(data_path="location", frame=fr)
                if "scale" in tf:
                    sc = float(tf["scale"])
                    obj.scale = (sc, sc, sc)
                    obj.keyframe_insert(data_path="scale", frame=fr)
                if "rotation" in tf:
                    obj.rotation_euler = _base_rotation_euler(float(tf["rotation"]), axis_mode)
                    obj.keyframe_insert(data_path="rotation_euler", frame=fr)
                if "opacity" in tf and mix is not None:
                    mix.inputs["Factor"].default_value = float(tf["opacity"])
                    mix.inputs["Factor"].keyframe_insert(data_path="default_value", frame=fr)

            _set_fcurve_interpolation(obj.animation_data, "location", interp)
            _set_fcurve_interpolation(obj.animation_data, "scale", interp)
            _set_fcurve_interpolation(obj.animation_data, "rotation_euler", interp)
            _set_fcurve_interpolation(mat.node_tree.animation_data, "default_value", interp)
            created.append(obj)

    return created
