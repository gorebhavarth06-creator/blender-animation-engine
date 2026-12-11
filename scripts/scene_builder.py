"""Modular 2D scene builder for Autonomous Animation Studio (Blender 5.3.1+).

Builds 2D orthographic scenes, collection hierarchies, render settings, and
alpha-transparent PNG image planes from shared JSON configuration files
without modifying pre-existing Blender objects or collections.
"""

from __future__ import annotations

import json
import logging
import math
from pathlib import Path
from typing import Any

import bmesh
import bpy

logger = logging.getLogger("studio.scene_builder")
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("[%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_handler)
logger.setLevel(logging.INFO)

DEFAULT_COLLECTIONS = ("Background", "Characters", "Props", "Typography")


def load_json(path: str | Path) -> dict[str, Any]:
    """Load and parse a JSON configuration file."""
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"JSON config file not found: {file_path}")
    try:
        with file_path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {file_path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Expected top-level JSON object in {file_path}")
    return data


def _get_or_create_collection(
    name: str, parent_collection: bpy.types.Collection
) -> bpy.types.Collection:
    """Return an existing child collection or create and link a new one."""
    existing = parent_collection.children.get(name)
    if existing is not None:
        return existing
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
    parent_collection.children.link(col)
    return col


def ensure_2d_collections(
    scene: bpy.types.Scene,
    root_collection_name: str | None = None,
    names: tuple[str, ...] = DEFAULT_COLLECTIONS,
) -> dict[str, bpy.types.Collection]:
    """Create organized 2D collections without disturbing existing ones."""
    parent = scene.collection
    if root_collection_name:
        parent = _get_or_create_collection(root_collection_name, scene.collection)

    collections: dict[str, bpy.types.Collection] = {}
    for col_name in names:
        collections[col_name] = _get_or_create_collection(col_name, parent)
    logger.info(
        "Ensured collections (%s) under '%s'",
        ", ".join(names),
        parent.name,
    )
    return collections


def configure_render_settings(
    scene: bpy.types.Scene,
    render_settings: dict[str, Any],
    project_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Apply FPS, resolution, engine, and color settings from JSON configs."""
    active_style = (
        (project_config or {}).get("style_profile")
        or render_settings.get("active_style_profile")
        or "kinetic_night"
    )
    presets = render_settings.get("presets", {})
    preset = presets.get(active_style, {})

    engine = preset.get("render_engine", "BLENDER_EEVEE")
    valid_engines = {
        item.identifier
        for item in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items
    }
    if engine not in valid_engines:
        raise ValueError(
            f"Unsupported render engine '{engine}'. Available in Blender {bpy.app.version_string}: {sorted(valid_engines)}"
        )
    scene.render.engine = engine

    canvas = (project_config or {}).get("canvas", {})
    width = int(
        preset.get("internal_width")
        or canvas.get("output_width")
        or preset.get("output_width")
        or 1920
    )
    height = int(
        preset.get("internal_height")
        or canvas.get("output_height")
        or preset.get("output_height")
        or 1080
    )
    fps = int(canvas.get("fps") or preset.get("fps") or 24)

    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.fps = fps

    if "filter_size" in preset:
        scene.render.filter_size = float(preset["filter_size"])

    cm = preset.get("color_management", {})
    if "view_transform" in cm:
        scene.view_settings.view_transform = cm["view_transform"]
    if "look" in cm:
        scene.view_settings.look = cm["look"]

    applied = {
        "style_profile": active_style,
        "engine": scene.render.engine,
        "resolution": (width, height),
        "fps": fps,
        "filter_size": scene.render.filter_size,
        "view_transform": scene.view_settings.view_transform,
    }
    logger.info("Configured render settings on '%s': %s", scene.name, applied)
    return applied


def create_2d_camera(
    collection: bpy.types.Collection,
    name: str = "Studio_2D_Camera",
    ortho_scale: float = 10.0,
    location: tuple[float, float, float] = (0.0, -10.0, 0.0),
    rotation_deg: tuple[float, float, float] = (90.0, 0.0, 0.0),
    clip_start: float = 0.1,
    clip_end: float = 100.0,
    set_active: bool = False,
    scene: bpy.types.Scene | None = None,
) -> bpy.types.Object:
    """Create or update a configurable orthographic 2D camera."""
    cam_obj = bpy.data.objects.get(name)
    if cam_obj is None:
        cam_data = bpy.data.cameras.new(f"{name}_Data")
        cam_obj = bpy.data.objects.new(name, cam_data)
        collection.objects.link(cam_obj)
    elif cam_obj.type != "CAMERA":
        raise TypeError(f"Object '{name}' exists but is type '{cam_obj.type}', expected 'CAMERA'")
    elif cam_obj.name not in collection.objects:
        collection.objects.link(cam_obj)

    cam_data = cam_obj.data
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = float(ortho_scale)
    cam_data.clip_start = float(clip_start)
    cam_data.clip_end = float(clip_end)

    cam_obj.location = location
    cam_obj.rotation_euler = tuple(math.radians(a) for a in rotation_deg)

    if set_active:
        target_scene = scene or bpy.context.scene
        target_scene.camera = cam_obj

    logger.info(
        "Configured ORTHO camera '%s' (ortho_scale=%.2f, loc=%s, rot_deg=%s)",
        cam_obj.name,
        ortho_scale,
        location,
        rotation_deg,
    )
    return cam_obj


def _build_shadeless_alpha_material(
    mat_name: str,
    image: bpy.types.Image,
    interpolation: str = "Linear",
    alpha_clip: bool = False,
) -> bpy.types.Material:
    """Create a shadeless Emission + Transparent BSDF material preserving PNG alpha."""
    mat = bpy.data.materials.new(name=mat_name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    tex_node = nt.nodes.new("ShaderNodeTexImage")
    tex_node.image = image
    tex_node.interpolation = interpolation
    tex_node.extension = "CLIP"
    tex_node.location = (-400, 0)

    emit_node = nt.nodes.new("ShaderNodeEmission")
    emit_node.inputs["Strength"].default_value = 1.0
    emit_node.location = (-100, 120)

    trans_node = nt.nodes.new("ShaderNodeBsdfTransparent")
    trans_node.location = (-100, -100)

    mix_node = nt.nodes.new("ShaderNodeMixShader")
    mix_node.location = (180, 20)

    out_node = nt.nodes.new("ShaderNodeOutputMaterial")
    out_node.location = (400, 20)

    nt.links.new(tex_node.outputs["Color"], emit_node.inputs["Color"])
    nt.links.new(tex_node.outputs["Alpha"], mix_node.inputs["Factor"])
    nt.links.new(trans_node.outputs["BSDF"], mix_node.inputs[1])
    nt.links.new(emit_node.outputs["Emission"], mix_node.inputs[2])
    nt.links.new(mix_node.outputs["Shader"], out_node.inputs["Surface"])

    if alpha_clip and hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "DITHERED"

    return mat


def import_transparent_png_plane(
    image_path: str | Path,
    collection: bpy.types.Collection,
    name: str | None = None,
    height_units: float = 2.0,
    depth_offset: float = 0.0,
    axis_mode: str = "XZ",
    interpolation: str = "Linear",
    alpha_clip: bool = False,
) -> bpy.types.Object:
    """Import a PNG with alpha as a UV-mapped, shadeless 2D mesh plane.

    axis_mode='XZ' places the plane facing -Y (matching a camera at Y=-10).
    axis_mode='XY' places the plane facing +Z (matching a top-down camera).
    """
    img_path = Path(image_path)
    if not img_path.is_file():
        raise FileNotFoundError(f"PNG asset not found: {img_path}")

    image = bpy.data.images.load(str(img_path), check_existing=True)
    px_w, px_h = image.size[0], image.size[1]
    if px_w <= 0 or px_h <= 0:
        raise ValueError(f"Image '{img_path}' has invalid dimensions ({px_w}x{px_h})")

    aspect = px_w / px_h
    half_h = height_units * 0.5
    half_w = half_h * aspect

    obj_name = name or img_path.stem
    mesh = bpy.data.meshes.new(f"{obj_name}_Mesh")
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    if axis_mode.upper() == "XZ":
        coords = [
            (-half_w, depth_offset, -half_h),
            (half_w, depth_offset, -half_h),
            (half_w, depth_offset, half_h),
            (-half_w, depth_offset, half_h),
        ]
    elif axis_mode.upper() == "XY":
        coords = [
            (-half_w, -half_h, depth_offset),
            (half_w, -half_h, depth_offset),
            (half_w, half_h, depth_offset),
            (-half_w, half_h, depth_offset),
        ]
    else:
        bm.free()
        raise ValueError(f"Unsupported axis_mode '{axis_mode}'; use 'XZ' or 'XY'")

    verts = [bm.verts.new(c) for c in coords]
    face = bm.faces.new(verts)
    uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    for loop, uv in zip(face.loops, uvs):
        loop[uv_layer].uv = uv

    bm.to_mesh(mesh)
    bm.free()

    mat = _build_shadeless_alpha_material(
        mat_name=f"{obj_name}_Mat",
        image=image,
        interpolation=interpolation,
        alpha_clip=alpha_clip,
    )
    mesh.materials.append(mat)

    obj = bpy.data.objects.new(obj_name, mesh)
    collection.objects.link(obj)
    logger.info(
        "Imported transparent PNG plane '%s' (%dx%d, depth=%.2f, axis=%s)",
        obj.name,
        px_w,
        px_h,
        depth_offset,
        axis_mode,
    )
    return obj


def _set_camera_fcurve_interpolation(
    anim_data: bpy.types.AnimData | None,
    data_path: str,
    interpolation: str = "BEZIER",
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


def animate_camera_from_instructions(
    camera_obj: bpy.types.Object,
    instructions: dict[str, Any] | str | Path,
) -> int:
    """Keyframe camera location, rotation, and ortho_scale from animation_instructions.json."""
    if camera_obj is None or camera_obj.type != "CAMERA":
        raise TypeError("animate_camera_from_instructions requires a CAMERA object")

    cfg = load_json(instructions) if isinstance(instructions, (str, Path)) else instructions
    keyframed = 0

    for shot in cfg.get("shots", []):
        for kf in shot.get("camera_keyframes", []):
            frame = int(kf["frame"])
            interp = kf.get("interpolation", "BEZIER")
            if "location" in kf:
                camera_obj.location = tuple(float(v) for v in kf["location"])
                camera_obj.keyframe_insert(data_path="location", frame=frame)
                _set_camera_fcurve_interpolation(camera_obj.animation_data, "location", interp)
            if "rotation_deg" in kf:
                camera_obj.rotation_euler = tuple(math.radians(float(a)) for a in kf["rotation_deg"])
                camera_obj.keyframe_insert(data_path="rotation_euler", frame=frame)
                _set_camera_fcurve_interpolation(camera_obj.animation_data, "rotation_euler", interp)
            elif "rotation_euler" in kf:
                camera_obj.rotation_euler = tuple(float(a) for a in kf["rotation_euler"])
                camera_obj.keyframe_insert(data_path="rotation_euler", frame=frame)
                _set_camera_fcurve_interpolation(camera_obj.animation_data, "rotation_euler", interp)
            if "ortho_scale" in kf:
                camera_obj.data.ortho_scale = float(kf["ortho_scale"])
                camera_obj.data.keyframe_insert(data_path="ortho_scale", frame=frame)
                _set_camera_fcurve_interpolation(camera_obj.data.animation_data, "ortho_scale", interp)
            keyframed += 1

    logger.info("Applied %d camera keyframe(s) to '%s'", keyframed, camera_obj.name)
    return keyframed


def build_scene_from_configs(
    project_config_path: str | Path | None = None,
    render_settings_path: str | Path | None = None,
    scene_name: str | None = None,
    root_collection_name: str | None = None,
    set_active_camera: bool = False,
) -> dict[str, Any]:
    """Build or configure a 2D studio scene from JSON config templates."""
    project_cfg = load_json(project_config_path) if project_config_path else {}
    render_cfg = load_json(render_settings_path) if render_settings_path else {}

    if scene_name:
        scene = bpy.data.scenes.get(scene_name) or bpy.data.scenes.new(scene_name)
    else:
        scene = bpy.context.scene

    collections = ensure_2d_collections(scene, root_collection_name=root_collection_name)
    applied_render = configure_render_settings(scene, render_cfg, project_cfg)

    cam_name = f"{root_collection_name}_Camera" if root_collection_name else "Studio_2D_Camera"
    cam_obj = create_2d_camera(
        collection=scene.collection if not root_collection_name else bpy.data.collections[root_collection_name],
        name=cam_name,
        ortho_scale=10.0,
        location=(0.0, -10.0, 0.0),
        rotation_deg=(90.0, 0.0, 0.0),
        set_active=set_active_camera,
        scene=scene,
    )

    return {
        "scene": scene.name,
        "collections": {k: v.name for k, v in collections.items()},
        "camera": cam_obj.name,
        "render": applied_render,
    }
