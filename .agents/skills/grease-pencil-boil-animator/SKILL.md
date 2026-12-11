---
name: grease-pencil-boil-animator
description: >-
  Animation Department skill. Builds Blender 5.3.1 2D scenes, imports transparent
  artwork, rigs Grease Pencil v3 animations and line boil, animates cameras and
  kinetic typography, and automates repetitive tasks with modular Python scripts.
---

# grease-pencil-boil-animator — Animation Department

## Role
Assemble the Blender `5.3.1` 2D project, import and layer all prepared artwork, rig Grease Pencil v3 line/boil animations, handle multi-pose/expression character switching, animate cameras and typography, and automate repetitive scene setup via modular Blender Python (`bpy`) scripts.

## Dependencies
- **Upstream:** `lyric-beat-storyboarder` (`config/storyboard_shots.json`), `stylized-2d-asset-designer` (`config/asset_specs.json`).
- **Downstream:** `style-compositor-shader`.

## Required Inputs
1. `config/project.json` — `style_profile`, `fps`, and paths.
2. `config/storyboard_shots.json` — shot frame ranges, `character_states` (pose/expression IDs), camera movements, transitions, and typography cues.
3. `config/asset_specs.json` — asset file paths, dimensions, `poses` and `expressions` mappings.
4. Prepared assets under `assets/`.

## Expected Outputs
1. `config/animation_instructions.json` — deterministic scene/layer/keyframe/pose-swap specification (following `config/animation_instructions.template.json`).
2. Modular Blender Python scripts in `scripts/` (standard Python + `bpy` only).
3. `projects/scene_main.blend` (or per-shot `.blend` files) containing organized collections, 2D camera rigs, `GREASEPENCIL` objects, pose-swapped character planes, and keyframed animations.

## Verified Blender 5.3.1 API Rules
Use Grease Pencil v3 APIs verified on Blender `5.3.1` (do **not** use legacy 3.x/4.2 `GPENCIL` or `grease_pencil_modifiers` APIs):
- **Object & Data Types:**
  - Object type is `'GREASEPENCIL'`; datablocks live in `bpy.data.grease_pencils` (`GreasePencil` → `GreasePencilLayer` → `GreasePencilFrame` → `GreasePencilDrawing`).
  - Create strokes via `drawing.add_strokes(sizes=[...])` on `GreasePencilDrawing` (`[TO VERIFY IN STEP 2]`: exact point position/radius attribute write pattern on `GreasePencilDrawing` strokes).
- **Modifiers (`obj.modifiers.new(name, type)`):**
  - Line Boil: `'GREASE_PENCIL_NOISE'` — verified properties: `factor`, `factor_strength`, `factor_thickness`, `use_random`, `step`, `noise_scale`, `noise_offset`, `seed`, `random_mode`, `tree_node_filter`.
  - Stroke Reveal: `'GREASE_PENCIL_BUILD'` — verified properties: `mode`, `transition`, `start_delay`, `length`, `time_mode`, `frame_start`, `frame_end`, `use_restrict_frame_range`, `use_fading`.
  - Additional GP modifiers available: `'GREASE_PENCIL_OPACITY'`, `'GREASE_PENCIL_THICKNESS'`, `'GREASE_PENCIL_TIME'`, `'GREASE_PENCIL_OUTLINE'`, `'GREASE_PENCIL_SMOOTH'`.
- **Transparent 2D Asset Import:**
  - Built-in operators available: `bpy.ops.image.import_as_mesh_planes` and `bpy.ops.image.convert_to_mesh_plane` (`[TO VERIFY IN STEP 2]`: exact operator kwargs for alpha blend mode and emission/shadeless setup in 5.3.1).
- **Pose & Expression Swapping:**
  - Map `character_states` from `storyboard_shots.json` into `pose_swaps` in `animation_instructions.json` using `CONSTANT` interpolation on object visibility (`hide_viewport` / `hide_render`) or `GreasePencilLayer.frames`.

## Style-Specific Animation Rules

### Style A — `kinetic_night`
- **Camera:** Orthographic 2D camera with **smooth Bezier keyframes** (`pan_up`, `drift`, `zoom`) across layered Z-depth planes (`background` at `-5.0`, `characters/props` at `0.0`, `typography` at `+1.0`).
- **Line & Scribble Boil:** Apply `'GREASE_PENCIL_NOISE'` (`step: 2`, `use_random: True`) on hand-drawn strokes or cycle multi-frame scribble overlays.
- **Reveals & Props:** Use `'GREASE_PENCIL_BUILD'` for stroke draw-ons (e.g., crescent moon) and smooth keyframed transforms for object splits, expanding orbs, and rotating clock hands.
- **Kinetic Typography:** Animate lyric text objects/cutouts with eased position, scale, rotation, and opacity keyframes aligned to vocal cues.

### Style B — `retro_dither`
- **Camera:** Locked orthographic camera; switch scenes via **hard cuts** (`CONSTANT` interpolation).
- **Frame-by-Frame & Stepped Motion:** Use **stepped (`CONSTANT`) interpolation** at 8–12 fps effective rate. Cycle 2–3 hand-drawn pose/boil frames per shot or apply stepped `'GREASE_PENCIL_NOISE'` (`step: 3`) with zero smooth tweening.

## Procedure
1. **Generate Animation Spec:** Translate `storyboard_shots.json` (`character_states`, `camera`, `typography_cue`) and `asset_specs.json` (`poses`, `expressions`) into `config/animation_instructions.json`.
2. **Script Scene Assembly:** Write/run modular `bpy` scripts in `scripts/` to create collections, import transparent planes/Grease Pencil layers, rig pose swaps, and set camera/text keyframes.
3. **Verify Timing:** Scrub frame ranges against `start_frame`/`end_frame` in `storyboard_shots.json` to ensure zero overlap or missing frames.

## Constraints
- Keep `bpy` scripts modular, reusable, and free of hardcoded absolute paths (resolve relative to project root).
- Do not bake final compositor look-dev here; leave shading/post-processing to `style-compositor-shader`.
