"""Modular Grease Pencil v3 boil & pose-swap rig for Blender 5.3.1+.

Supports:
- Creating GREASEPENCIL objects, layers, frames, and strokes via GP v3 APIs.
- Subtle, organic line boil using GREASE_PENCIL_NOISE (stepped or keyframed).
- Stroke draw-on reveals using GREASE_PENCIL_BUILD.
- Discrete character pose/expression swaps with CONSTANT interpolation via
  Blender 5.3.1 Slotted Actions (both object visibility and GP layer hiding).
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import bpy

logger = logging.getLogger("studio.gp_boil_rig")
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("[%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_handler)
logger.setLevel(logging.INFO)


def _set_fcurve_interpolation(
    anim_data: bpy.types.AnimData | None,
    data_path: str,
    interpolation: str = "CONSTANT",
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


def create_gp_material(
    name: str,
    stroke_color: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
    fill_color: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0),
    show_stroke: bool = True,
    show_fill: bool = False,
) -> bpy.types.Material:
    """Create or reuse a Grease Pencil v3 material."""
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name=name)
    if not getattr(mat, "is_grease_pencil", False):
        bpy.data.materials.create_gpencil_data(mat)

    gp_mat = mat.grease_pencil
    gp_mat.show_stroke = bool(show_stroke)
    gp_mat.show_fill = bool(show_fill)
    gp_mat.color = stroke_color
    gp_mat.fill_color = fill_color
    return mat


def set_gp_lighting(gp_obj: bpy.types.Object, use_lights: bool = True) -> None:
    """Set `use_lights` across all Grease Pencil layers on `gp_obj`."""
    if gp_obj is None or gp_obj.type != "GREASEPENCIL":
        raise TypeError("set_gp_lighting requires a GREASEPENCIL object")
    for layer in gp_obj.data.layers:
        layer.use_lights = bool(use_lights)
    logger.info("Set use_lights=%s on '%s' (%d layer(s))", bool(use_lights), gp_obj.name, len(gp_obj.data.layers))


def create_grease_pencil_object(
    name: str,
    collection: bpy.types.Collection,
    layer_name: str = "Main",
    material: bpy.types.Material | None = None,
    stroke_depth_order: str = "3D",
    use_lights: bool = True,
) -> bpy.types.Object:
    """Create a new GREASEPENCIL object and link it to the target collection."""
    gp_data = bpy.data.grease_pencils.new(f"{name}_Data")
    gp_data.stroke_depth_order = stroke_depth_order
    if layer_name:
        lay = gp_data.layers.new(layer_name)
        lay.use_lights = bool(use_lights)
    if material is not None:
        gp_data.materials.append(material)

    gp_obj = bpy.data.objects.new(name, gp_data)
    collection.objects.link(gp_obj)
    logger.info("Created GREASEPENCIL object '%s' in '%s' (use_lights=%s)", gp_obj.name, collection.name, bool(use_lights))
    return gp_obj


def draw_strokes_on_frame(
    gp_obj: bpy.types.Object,
    layer_name: str,
    frame_number: int,
    strokes_data: list[dict[str, Any]],
    material_index: int = 0,
) -> bpy.types.GreasePencilFrame:
    """Draw one or more strokes onto a Grease Pencil layer frame.

    Each item in strokes_data is a dict:
      - points: list of (x, y, z) tuples
      - radius: float (default 0.03) or list of floats per point
      - opacity: float (default 1.0)
      - cyclic: bool (default False)
    """
    if gp_obj is None or gp_obj.type != "GREASEPENCIL":
        raise TypeError("gp_obj must be a valid GREASEPENCIL object")
    if not strokes_data:
        raise ValueError("strokes_data must be non-empty")

    gp_data = gp_obj.data
    layer = gp_data.layers.get(layer_name) or gp_data.layers.new(layer_name)
    frame = layer.get_frame_at(frame_number)
    if frame is None or frame.frame_number != frame_number:
        frame = layer.frames.new(frame_number)

    drawing = frame.drawing
    sizes = [len(s["points"]) for s in strokes_data]
    if any(sz < 2 for sz in sizes):
        raise ValueError("Every stroke must contain at least 2 points")

    start_idx = len(drawing.strokes)
    drawing.add_strokes(sizes=sizes)

    for offset, stroke_spec in enumerate(strokes_data):
        stroke = drawing.strokes[start_idx + offset]
        stroke.material_index = int(stroke_spec.get("material_index", material_index))
        stroke.cyclic = bool(stroke_spec.get("cyclic", False))

        radii = stroke_spec.get("radius", 0.03)
        opacity = float(stroke_spec.get("opacity", 1.0))
        pts = stroke_spec["points"]

        for i, pos in enumerate(pts):
            pt = stroke.points[i]
            pt.position = pos
            pt.radius = float(radii[i] if isinstance(radii, (list, tuple)) else radii)
            pt.opacity = opacity

    logger.info(
        "Drew %d stroke(s) on '%s' layer '%s' frame %d",
        len(strokes_data),
        gp_obj.name,
        layer.name,
        frame_number,
    )
    return frame


def apply_line_boil(
    gp_obj: bpy.types.Object,
    name: str = "Line_Boil",
    factor: float = 0.015,
    factor_strength: float = 0.05,
    factor_thickness: float = 0.08,
    step: int = 2,
    noise_scale: float = 1.0,
    seed: int = 1,
    use_random: bool = True,
    random_mode: str = "STEP",
    layer_filter: str | None = None,
) -> bpy.types.Modifier:
    """Apply subtle, organic Grease Pencil line boil via GREASE_PENCIL_NOISE."""
    if gp_obj is None or gp_obj.type != "GREASEPENCIL":
        raise TypeError("apply_line_boil requires a GREASEPENCIL object")
    if step < 1:
        raise ValueError("step must be >= 1")
    if random_mode not in ("STEP", "KEYFRAME"):
        raise ValueError("random_mode must be 'STEP' or 'KEYFRAME'")

    mod = gp_obj.modifiers.get(name)
    if mod is None:
        mod = gp_obj.modifiers.new(name=name, type="GREASE_PENCIL_NOISE")
    elif mod.type != "GREASE_PENCIL_NOISE":
        raise TypeError(f"Modifier '{name}' on '{gp_obj.name}' is '{mod.type}', expected 'GREASE_PENCIL_NOISE'")

    mod.factor = float(factor)
    mod.factor_strength = float(factor_strength)
    mod.factor_thickness = float(factor_thickness)
    mod.use_random = bool(use_random)
    mod.random_mode = random_mode
    mod.step = int(step)
    mod.noise_scale = float(noise_scale)
    mod.seed = int(seed)
    if layer_filter:
        mod.tree_node_filter = layer_filter

    logger.info(
        "Applied GREASE_PENCIL_NOISE '%s' on '%s' (factor=%.3f, thickness=%.3f, step=%d, seed=%d)",
        mod.name,
        gp_obj.name,
        factor,
        factor_thickness,
        step,
        seed,
    )
    return mod


def apply_stroke_build(
    gp_obj: bpy.types.Object,
    name: str = "Stroke_Build",
    frame_start: int = 1,
    length: int = 18,
    mode: str = "SEQUENTIAL",
    transition: str = "GROW",
    use_restrict_frame_range: bool = True,
) -> bpy.types.Modifier:
    """Apply a GREASE_PENCIL_BUILD modifier for animated stroke draw-on reveals."""
    if gp_obj is None or gp_obj.type != "GREASEPENCIL":
        raise TypeError("apply_stroke_build requires a GREASEPENCIL object")

    mod = gp_obj.modifiers.get(name)
    if mod is None:
        mod = gp_obj.modifiers.new(name=name, type="GREASE_PENCIL_BUILD")

    mod.mode = mode
    mod.transition = transition
    mod.use_restrict_frame_range = bool(use_restrict_frame_range)
    mod.frame_start = int(frame_start)
    mod.frame_end = int(frame_start + max(1, length))
    mod.length = int(max(1, length))

    logger.info(
        "Applied GREASE_PENCIL_BUILD '%s' on '%s' (frames %d-%d, mode=%s)",
        mod.name,
        gp_obj.name,
        mod.frame_start,
        mod.frame_end,
        mode,
    )
    return mod


def apply_pose_swaps(
    pose_swaps: list[dict[str, Any]],
    pose_object_map: dict[str, bpy.types.Object] | None = None,
    gp_obj: bpy.types.Object | None = None,
    gp_layer_map: dict[str, str] | None = None,
) -> int:
    """Keyframe discrete pose/expression swaps with CONSTANT interpolation.

    Supports both:
    - pose_object_map: {pose_id: Object} (toggles hide_viewport & hide_render)
    - gp_obj + gp_layer_map: {pose_id: gp_layer_name} (toggles layer.hide)
    """
    if not pose_swaps:
        return 0

    sorted_swaps = sorted(pose_swaps, key=lambda s: int(s["frame"]))
    keyframed_count = 0

    if pose_object_map:
        all_objs = list(pose_object_map.values())
        for swap in sorted_swaps:
            frame = int(swap["frame"])
            active_key = swap["pose_id"]
            combo_key = f"{swap['pose_id']}::{swap.get('expression_id', '')}"
            target_obj = pose_object_map.get(combo_key) or pose_object_map.get(active_key)
            if target_obj is None:
                logger.warning("No object mapped for pose swap '%s' at frame %d", active_key, frame)
                continue

            for obj in all_objs:
                is_hidden = obj != target_obj
                obj.hide_viewport = is_hidden
                obj.hide_render = is_hidden
                obj.keyframe_insert(data_path="hide_viewport", frame=frame)
                obj.keyframe_insert(data_path="hide_render", frame=frame)
                _set_fcurve_interpolation(obj.animation_data, "hide_viewport", "CONSTANT")
                _set_fcurve_interpolation(obj.animation_data, "hide_render", "CONSTANT")
            keyframed_count += 1

    if gp_obj is not None and gp_layer_map:
        if gp_obj.type != "GREASEPENCIL":
            raise TypeError("gp_obj must be GREASEPENCIL when using gp_layer_map")
        gp_data = gp_obj.data
        for swap in sorted_swaps:
            frame = int(swap["frame"])
            active_layer_name = gp_layer_map.get(swap["pose_id"])
            if not active_layer_name:
                logger.warning("No GP layer mapped for pose '%s' at frame %d", swap["pose_id"], frame)
                continue

            for pose_id, layer_name in gp_layer_map.items():
                layer = gp_data.layers.get(layer_name)
                if layer is None:
                    continue
                layer.hide = layer_name != active_layer_name
                layer.keyframe_insert(data_path="hide", frame=frame)
            _set_fcurve_interpolation(gp_data.animation_data, "hide", "CONSTANT")
            keyframed_count += 1

    logger.info("Applied %d discrete CONSTANT pose swap(s)", keyframed_count)
    return keyframed_count


def rig_from_animation_instructions(
    instructions: dict[str, Any] | str | Path,
    scene: bpy.types.Scene | None = None,
    target_objects: dict[str, bpy.types.Object] | None = None,
    pose_object_map: dict[str, bpy.types.Object] | None = None,
    gp_layer_map: dict[str, str] | None = None,
    gp_layer_maps: dict[str, dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Apply FPS, frame range, lighting, line boil, build reveals, and pose swaps from JSON."""
    if isinstance(instructions, (str, Path)):
        with Path(instructions).open("r", encoding="utf-8") as handle:
            cfg = json.load(handle)
    else:
        cfg = instructions

    target_scene = scene or bpy.context.scene
    sc_cfg = cfg.get("scene_settings", {})
    if "fps" in sc_cfg:
        target_scene.render.fps = int(sc_cfg["fps"])
    if "frame_start" in sc_cfg:
        target_scene.frame_start = int(sc_cfg["frame_start"])
    if "frame_end" in sc_cfg:
        target_scene.frame_end = int(sc_cfg["frame_end"])

    boil_applied = 0
    builds_applied = 0
    swaps_applied = 0
    objs = target_objects or {}

    for shot in cfg.get("shots", []):
        for layer_spec in shot.get("layers", []):
            asset_id = layer_spec.get("asset_id")
            if asset_id in objs and objs[asset_id].type == "GREASEPENCIL":
                gp_obj = objs[asset_id]
                if "use_lights" in layer_spec:
                    set_gp_lighting(gp_obj, use_lights=bool(layer_spec["use_lights"]))
                boil = layer_spec.get("boil", {})
                if boil.get("enabled"):
                    apply_line_boil(
                        gp_obj,
                        factor=boil.get("factor", 0.015),
                        factor_thickness=boil.get("factor_thickness", 0.08),
                        step=boil.get("step", 2),
                        use_random=boil.get("use_random", True),
                    )
                    boil_applied += 1

        for act in shot.get("grease_pencil_actions", []):
            t_name = act.get("target")
            if act.get("modifier") == "GREASE_PENCIL_BUILD" and t_name in objs:
                apply_stroke_build(
                    objs[t_name],
                    frame_start=act.get("frame_start", 1),
                    length=act.get("length", 18),
                    mode=act.get("mode", "SEQUENTIAL"),
                    use_restrict_frame_range=act.get("use_restrict_frame_range", True),
                )
                builds_applied += 1

        shot_swaps = shot.get("pose_swaps", [])
        if shot_swaps:
            if pose_object_map:
                swaps_applied += apply_pose_swaps(shot_swaps, pose_object_map=pose_object_map)
            if gp_layer_maps:
                for char_id, lmap in gp_layer_maps.items():
                    char_swaps = [s for s in shot_swaps if s.get("character_id") == char_id]
                    if char_swaps and char_id in objs:
                        swaps_applied += apply_pose_swaps(char_swaps, gp_obj=objs[char_id], gp_layer_map=lmap)
            elif gp_layer_map:
                char_id = shot_swaps[0].get("character_id")
                gp_target = objs.get(char_id) or next((o for o in objs.values() if o.type == "GREASEPENCIL"), None)
                if gp_target is not None:
                    swaps_applied += apply_pose_swaps(shot_swaps, gp_obj=gp_target, gp_layer_map=gp_layer_map)

    return {
        "scene": target_scene.name,
        "fps": target_scene.render.fps,
        "frame_range": (target_scene.frame_start, target_scene.frame_end),
        "boil_applied": boil_applied,
        "builds_applied": builds_applied,
        "swaps_applied": swaps_applied,
    }
