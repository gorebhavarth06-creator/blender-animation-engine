---
name: style-compositor-shader
description: >-
  Visual Effects Department skill. Configures Blender 5.3.1 Compositor node
  groups, shaders, and render presets to achieve Kinetic Night (glow, chromatic
  aberration, grain) or Retro Dither (ordered dithering, 1-bit pixelation).
---

# style-compositor-shader — Visual Effects Department

## Role
Own the final surface finish, lighting atmosphere, and render pipeline configuration inside Blender `5.3.1` so the animated scene matches the exact visual texture of the chosen style profile.

## Dependencies
- **Upstream:** `grease-pencil-boil-animator` (`projects/scene_main.blend`, `config/animation_instructions.json`).
- **Downstream:** `audio-sync-finisher`.

## Required Inputs
1. `config/project.json` — active `style_profile` and output resolution.
2. `config/render_settings.template.json` (instantiated as `config/render_settings.json`).
3. `projects/scene_main.blend` — animated scene from `grease-pencil-boil-animator`.
4. Texture overlays from `assets/textures/` (e.g., grain overlays or `retro_ui_frame.png`).

## Expected Outputs
1. `config/render_settings.json` — finalized render, color management, and compositor parameters.
2. Reusable Blender `5.3.1` Compositor node-group setups / shader presets (stored in `scripts/` as `bpy` node-builder modules or library `.blend` assets).
3. Rendered image sequence or intermediate video pass in `renders/`.

## Verified Blender 5.3.1 Render & Compositor Rules
- **Render Engine:** Set `scene.render.engine = 'BLENDER_EEVEE'` (the verified EEVEE identifier in Blender `5.3.1`; `BLENDER_EEVEE_NEXT` does **not** exist in `5.3.1`).
- **Compositor API:** `scene.node_tree` does **not** exist in Blender `5.3.1`. Compositing is driven via `scene.use_nodes = True` and **`scene.compositing_node_group`** (a `CompositorNodeTree` datablock), alongside `scene.compositor_effects` (`[TO VERIFY IN STEP 2]`: exact creation/wiring of `Render Layers` input and `NodeGroupOutput` inside `scene.compositing_node_group`).
- **Verified Compositor Node Classes in `5.3.1`:**
  - `CompositorNodeGlare`, `CompositorNodeLensdist`, `CompositorNodePixelate`, `CompositorNodeScale`, `CompositorNodeColorBalance`, `CompositorNodeBlur`, `CompositorNodeFilter`, `CompositorNodeImage`, `CompositorNodeGroup`, `CompositorNodeViewer`.
  - (`[TO VERIFY IN STEP 2]`: exact socket names and enum values on `CompositorNodeGlare` and `CompositorNodeLensdist` in `5.3.1`).

## Style-Specific VFX & Render Rules

### Style A — `kinetic_night`
- **Glow & Bloom:** `CompositorNodeGlare` configured for `FOG_GLOW` (high threshold so only white line art, pink heart, and bright stars bloom).
- **Chromatic Aberration:** Subtle `CompositorNodeLensdist` dispersion or R/B channel offset on typography/highlights.
- **Film Grain & Atmosphere:** Subtle animated noise/grain overlay blended over deep indigo/black atmospheric gradients; standard anti-aliased `filter_size: 1.5`.

### Style B — `retro_dither`
- **Low-Res Nearest-Neighbor Pipeline:** Render at low internal resolution (e.g., `512×342`) with `filter_size: 0.0` and `Color Management -> View Transform: Standard`, then upscale using nearest-neighbor (`NEAREST`) to target output resolution.
- **Ordered Dithering & Limited Palette:** Because Blender `5.3.1` has no built-in `CompositorNodeDither`, implement Bayer/ordered dithering via a reusable shader or compositor math `NodeGroup` clamping colors strictly to the project's indexed marker palette (`[TO VERIFY IN STEP 2]`: exact compositor math vs shader implementation).
- **No Soft FX:** Disable bloom, motion blur, and chromatic aberration; composite the crisp `retro_ui_frame.png` border over the viewport if enabled.

## Procedure
1. **Configure Render Settings:** Populate `config/render_settings.json` for the active `style_profile` using `'BLENDER_EEVEE'`.
2. **Build Compositor Node Group:** Assign a `CompositorNodeTree` to `scene.compositing_node_group` in `projects/scene_main.blend`.
3. **Test & Render Pass:** Render a representative test frame per shot category before rendering the full sequence to `renders/`.

## Constraints
- Use native Blender `5.3.1` nodes—no paid plugins or external compositing SaaS.
- Do not alter animation timing or keyframes owned by `grease-pencil-boil-animator`.
