"""Modular Blender 5.3.1+ Compositor preset system for 2D Animation Studio.

Uses Blender 5.3.1's `scene.compositing_node_group` (CompositorNodeTree) API
to build two distinct, reusable visual styles:
1. Kinetic Night: Fog Glow bloom, subtle chromatic aberration, film grain,
   and contrast/color grading.
2. Retro Dither: Low-resolution / pixelate crispness, true 4x4 Ordered Bayer
   dithering math, and limited-palette channel quantization.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import bpy

logger = logging.getLogger("studio.compositor_presets")
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("[%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_handler)
logger.setLevel(logging.INFO)


def _create_base_compositor_tree(
    name: str, overwrite: bool = True
) -> tuple[bpy.types.NodeTree, bpy.types.Node, bpy.types.Node]:
    """Create a CompositorNodeTree with Image input and Image output sockets."""
    existing = bpy.data.node_groups.get(name)
    if existing is not None:
        if overwrite:
            bpy.data.node_groups.remove(existing)
        else:
            raise FileExistsError(f"Compositor node group '{name}' already exists")

    nt = bpy.data.node_groups.new(name=name, type="CompositorNodeTree")
    nt.interface.new_socket(name="Image", in_out="INPUT", socket_type="NodeSocketColor")
    nt.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")

    grp_in = nt.nodes.new("NodeGroupInput")
    grp_in.location = (-800, 0)
    grp_out = nt.nodes.new("NodeGroupOutput")
    grp_out.location = (800, 0)
    return nt, grp_in, grp_out


def build_kinetic_night_compositor(
    name: str = "Studio_Kinetic_Night_Comp",
    glare_threshold: float = 0.85,
    glare_strength: float = 0.7,
    glare_size: int = 7,
    chromatic_dispersion: float = 0.008,
    grain_strength: float = 0.04,
    grain_scale: float = 350.0,
    brightness: float = 0.0,
    contrast: float = 0.08,
    overwrite: bool = True,
) -> bpy.types.NodeTree:
    """Build Kinetic Night compositor: Fog Glow, chromatic aberration, grain, contrast."""
    nt, grp_in, grp_out = _create_base_compositor_tree(name, overwrite=overwrite)
    links = nt.links

    # 1. Fog Glow bloom
    glare = nt.nodes.new("CompositorNodeGlare")
    glare.location = (-450, 120)
    glare.inputs["Type"].default_value = "Fog Glow"
    glare.inputs["Threshold"].default_value = float(glare_threshold)
    glare.inputs["Strength"].default_value = float(glare_strength)
    glare.inputs["Size"].default_value = float(glare_size)

    # 2. Subtle chromatic aberration
    lens = nt.nodes.new("CompositorNodeLensdist")
    lens.location = (-180, 120)
    lens.inputs["Dispersion"].default_value = float(chromatic_dispersion)
    lens.inputs["Fit"].default_value = True

    # 3. Contrast & brightness polish
    bc = nt.nodes.new("CompositorNodeBrightContrast")
    bc.location = (80, 120)
    bc.inputs["Brightness"].default_value = float(brightness)
    bc.inputs["Contrast"].default_value = float(contrast)

    # 4. Procedural film grain
    coords = nt.nodes.new("CompositorNodeImageCoordinates")
    coords.location = (-450, -220)

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.location = (-180, -220)
    noise.inputs["Scale"].default_value = float(grain_scale)
    noise.inputs["Detail"].default_value = 2.0

    mix_grain = nt.nodes.new("ShaderNodeMix")
    mix_grain.data_type = "RGBA"
    mix_grain.blend_type = "OVERLAY"
    mix_grain.clamp_factor = True
    mix_grain.location = (380, 60)
    mix_grain.inputs["Factor"].default_value = float(max(0.0, min(1.0, grain_strength)))

    links.new(grp_in.outputs["Image"], glare.inputs["Image"])
    links.new(glare.outputs["Image"], lens.inputs["Image"])
    links.new(lens.outputs["Image"], bc.inputs["Image"])

    links.new(coords.outputs["Normalized"], noise.inputs["Vector"])
    links.new(bc.outputs["Image"], mix_grain.inputs[6])  # A (RGBA)
    links.new(noise.outputs["Color"], mix_grain.inputs[7])  # B (RGBA)
    links.new(mix_grain.outputs[2], grp_out.inputs["Image"])  # Result (RGBA)

    logger.info("Built Kinetic Night compositor '%s'", nt.name)
    return nt


def _add_math(nt: bpy.types.NodeTree, op: str, loc: tuple[float, float], v0=None, v1=None) -> bpy.types.Node:
    node = nt.nodes.new("ShaderNodeMath")
    node.operation = op
    node.location = loc
    if v0 is not None:
        node.inputs[0].default_value = float(v0)
    if v1 is not None:
        node.inputs[1].default_value = float(v1)
    return node


def _build_bayer_4x4_threshold(
    nt: bpy.types.NodeTree, pixel_socket: bpy.types.NodeSocket, base_x: float, base_y: float
) -> bpy.types.NodeSocket:
    """Build exact 4x4 Ordered Bayer Dither threshold in [0, 1] from Pixel coords.

    b0 = 2 * |mod(x,2) - mod(y,2)| + mod(y,2)
    b1 = 2 * |floor(mod(x,4)/2) - floor(mod(y,4)/2)| + floor(mod(y,4)/2)
    threshold = (4 * b0 + b1 + 0.5) / 16.0
    """
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (base_x, base_y)
    nt.links.new(pixel_socket, sep.inputs["Vector"])

    def _bayer_2x2(sx, sy, y_off):
        diff = _add_math(nt, "SUBTRACT", (base_x + 360, y_off))
        nt.links.new(sx, diff.inputs[0])
        nt.links.new(sy, diff.inputs[1])

        absv = _add_math(nt, "ABSOLUTE", (base_x + 520, y_off))
        nt.links.new(diff.outputs["Value"], absv.inputs[0])

        mul2 = _add_math(nt, "MULTIPLY", (base_x + 680, y_off), v1=2.0)
        nt.links.new(absv.outputs["Value"], mul2.inputs[0])

        add_y = _add_math(nt, "ADD", (base_x + 840, y_off))
        nt.links.new(mul2.outputs["Value"], add_y.inputs[0])
        nt.links.new(sy, add_y.inputs[1])
        return add_y.outputs["Value"]

    # Level 0 (2x2 fine)
    x0 = _add_math(nt, "MODULO", (base_x + 180, base_y + 120), v1=2.0)
    y0 = _add_math(nt, "MODULO", (base_x + 180, base_y + 20), v1=2.0)
    nt.links.new(sep.outputs["X"], x0.inputs[0])
    nt.links.new(sep.outputs["Y"], y0.inputs[0])
    b0 = _bayer_2x2(x0.outputs["Value"], y0.outputs["Value"], base_y + 80)

    # Level 1 (2x2 coarse)
    mx4 = _add_math(nt, "MODULO", (base_x + 180, base_y - 120), v1=4.0)
    my4 = _add_math(nt, "MODULO", (base_x + 180, base_y - 220), v1=4.0)
    nt.links.new(sep.outputs["X"], mx4.inputs[0])
    nt.links.new(sep.outputs["Y"], my4.inputs[0])

    dx2 = _add_math(nt, "DIVIDE", (base_x + 320, base_y - 120), v1=2.0)
    dy2 = _add_math(nt, "DIVIDE", (base_x + 320, base_y - 220), v1=2.0)
    nt.links.new(mx4.outputs["Value"], dx2.inputs[0])
    nt.links.new(my4.outputs["Value"], dy2.inputs[0])

    x1 = _add_math(nt, "FLOOR", (base_x + 460, base_y - 120))
    y1 = _add_math(nt, "FLOOR", (base_x + 460, base_y - 220))
    nt.links.new(dx2.outputs["Value"], x1.inputs[0])
    nt.links.new(dy2.outputs["Value"], y1.inputs[0])
    b1 = _bayer_2x2(x1.outputs["Value"], y1.outputs["Value"], base_y - 160)

    # Combine (4*b0 + b1 + 0.5) / 16.0
    mul4 = _add_math(nt, "MULTIPLY", (base_x + 1020, base_y + 40), v1=4.0)
    nt.links.new(b0, mul4.inputs[0])

    sum_b = _add_math(nt, "ADD", (base_x + 1180, base_y))
    nt.links.new(mul4.outputs["Value"], sum_b.inputs[0])
    nt.links.new(b1, sum_b.inputs[1])

    add_half = _add_math(nt, "ADD", (base_x + 1340, base_y), v1=0.5)
    nt.links.new(sum_b.outputs["Value"], add_half.inputs[0])

    norm = _add_math(nt, "DIVIDE", (base_x + 1500, base_y), v1=16.0)
    nt.links.new(add_half.outputs["Value"], norm.inputs[0])
    return norm.outputs["Value"]


def build_retro_dither_compositor(
    name: str = "Studio_Retro_Dither_Comp",
    pixel_size: int = 3,
    dither_strength: float = 0.35,
    palette_levels: int = 3,
    overwrite: bool = True,
) -> bpy.types.NodeTree:
    """Build Retro Dither compositor: crisp pixelation, 4x4 Bayer dither, palette quantization."""
    if palette_levels < 2:
        raise ValueError("palette_levels must be >= 2")

    nt, grp_in, grp_out = _create_base_compositor_tree(name, overwrite=overwrite)
    links = nt.links

    pix = nt.nodes.new("CompositorNodePixelate")
    pix.location = (-580, 120)
    pix.inputs["Size"].default_value = max(1, int(pixel_size))
    links.new(grp_in.outputs["Image"], pix.inputs["Color"])

    coords = nt.nodes.new("CompositorNodeImageCoordinates")
    coords.location = (-580, -180)
    links.new(pix.outputs["Color"], coords.inputs["Image"])

    bayer_out = _build_bayer_4x4_threshold(nt, coords.outputs["Pixel"], -380, -220)

    # Center bayer around 0: (bayer - 0.5) * dither_strength
    sub_half = _add_math(nt, "SUBTRACT", (1200, -220), v1=0.5)
    links.new(bayer_out, sub_half.inputs[0])
    scaled_dither = _add_math(nt, "MULTIPLY", (1360, -220), v1=float(dither_strength))
    links.new(sub_half.outputs["Value"], scaled_dither.inputs[0])

    sep_col = nt.nodes.new("CompositorNodeSeparateColor")
    sep_col.location = (900, 140)
    links.new(pix.outputs["Color"], sep_col.inputs["Image"])

    comb_col = nt.nodes.new("CompositorNodeCombineColor")
    comb_col.location = (1950, 140)
    links.new(sep_col.outputs["Alpha"], comb_col.inputs["Alpha"])

    steps = float(palette_levels - 1)
    for idx, ch_name in enumerate(("Red", "Green", "Blue")):
        y_ch = 260 - idx * 140
        add_d = _add_math(nt, "ADD", (1520, y_ch))
        links.new(sep_col.outputs[ch_name], add_d.inputs[0])
        links.new(scaled_dither.outputs["Value"], add_d.inputs[1])

        mul_lv = _add_math(nt, "MULTIPLY", (1660, y_ch), v1=steps)
        links.new(add_d.outputs["Value"], mul_lv.inputs[0])

        rnd = _add_math(nt, "ROUND", (1790, y_ch))
        rnd.use_clamp = False
        links.new(mul_lv.outputs["Value"], rnd.inputs[0])

        div_lv = _add_math(nt, "DIVIDE", (1880, y_ch), v1=steps)
        div_lv.use_clamp = True
        links.new(rnd.outputs["Value"], div_lv.inputs[0])
        links.new(div_lv.outputs["Value"], comb_col.inputs[ch_name])

    grp_out.location = (2180, 140)
    links.new(comb_col.outputs["Image"], grp_out.inputs["Image"])

    logger.info(
        "Built Retro Dither compositor '%s' (pixel_size=%d, strength=%.2f, levels=%d)",
        nt.name,
        pixel_size,
        dither_strength,
        palette_levels,
    )
    return nt


def apply_compositor_preset(
    scene: bpy.types.Scene,
    style_profile: str,
    render_settings: dict[str, Any] | str | Path | None = None,
    replace_existing: bool = False,
    **overrides: Any,
) -> bpy.types.NodeTree:
    """Apply Kinetic Night or Retro Dither compositor & render settings to a scene."""
    if scene.compositing_node_group is not None and not replace_existing:
        raise RuntimeError(
            f"Scene '{scene.name}' already has compositing_node_group '{scene.compositing_node_group.name}'. "
            "Pass replace_existing=True to overwrite."
        )

    cfg: dict[str, Any] = {}
    if isinstance(render_settings, (str, Path)):
        with Path(render_settings).open("r", encoding="utf-8") as handle:
            cfg = json.load(handle)
    elif isinstance(render_settings, dict):
        cfg = render_settings

    preset = cfg.get("presets", {}).get(style_profile, {})
    comp_cfg = preset.get("compositor", {})
    scene.render.engine = preset.get("render_engine", "BLENDER_EEVEE")
    scene.use_nodes = True

    if style_profile == "kinetic_night":
        glare_cfg = comp_cfg.get("glare_bloom", {})
        ca_cfg = comp_cfg.get("chromatic_aberration", {})
        grain_cfg = comp_cfg.get("film_grain", {})
        node_group = build_kinetic_night_compositor(
            glare_threshold=overrides.get("glare_threshold", glare_cfg.get("threshold", 0.85)),
            glare_strength=overrides.get("glare_strength", 0.7),
            glare_size=overrides.get("glare_size", glare_cfg.get("size", 7)),
            chromatic_dispersion=overrides.get("chromatic_dispersion", ca_cfg.get("dispersion", 0.008)),
            grain_strength=overrides.get("grain_strength", grain_cfg.get("strength", 0.04)),
            contrast=overrides.get("contrast", 0.08),
        )
    elif style_profile == "retro_dither":
        if "internal_width" in preset and "internal_height" in preset:
            scene.render.resolution_x = int(overrides.get("internal_width", preset["internal_width"]))
            scene.render.resolution_y = int(overrides.get("internal_height", preset["internal_height"]))
        scene.render.filter_size = float(overrides.get("filter_size", preset.get("filter_size", 0.0)))
        scene.view_settings.view_transform = "Standard"
        node_group = build_retro_dither_compositor(
            pixel_size=overrides.get("pixel_size", 3),
            dither_strength=overrides.get("dither_strength", 0.35),
            palette_levels=overrides.get("palette_levels", 3),
        )
    else:
        raise ValueError(f"Unsupported style_profile '{style_profile}'; use 'kinetic_night' or 'retro_dither'")

    scene.compositing_node_group = node_group
    logger.info("Assigned compositor '%s' to scene '%s'", node_group.name, scene.name)
    return node_group
