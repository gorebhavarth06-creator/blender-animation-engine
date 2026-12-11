---
name: stylized-2d-asset-designer
description: >-
  Artwork Department skill. Designs and prepares hand-drawn characters,
  silhouettes, backgrounds, symbolic props, textures, and typography assets
  for Blender in both Kinetic Night and Retro Dither styles.
---

# stylized-2d-asset-designer — Artwork Department

## Role
Create and prepare all 2D visual assets required by the storyboard—characters, silhouettes, backgrounds, props, textures, and typography—in Blender-ready formats. Assets may be authored in external open-source 2D tools (e.g., Krita, GIMP, Inkscape, Aseprite/LibreSprite) or prepared as layered transparent PNGs/SVGs; not every asset must be generated inside Blender.

## Dependencies
- **Upstream:** `lyric-beat-storyboarder` (`config/storyboard_shots.json`).
- **Downstream:** `grease-pencil-boil-animator`.

## Required Inputs
1. `config/project.json` — `style_profile` and target canvas dimensions.
2. `config/storyboard_shots.json` — `required_assets`, `visual_metaphor`, and `typography_cue` per shot.

## Expected Outputs
1. **Asset Files** organized by category:
   - `assets/characters/` — transparent character cutouts (`.png`) and multi-pose sheets.
   - `assets/backgrounds/` — environment plates (oversized for panning in `kinetic_night`, card-sized for `retro_dither`).
   - `assets/props/` — symbolic objects (hearts, clocks, moons, open books, etc.) with alpha transparency.
   - `assets/textures/` — scribble/crayon brushes, grunge alpha masks, 1-bit dither patterns, or retro UI frame overlays.
   - `assets/typography/` — font files (`.ttf`/`.otf`) or pre-rendered distressed/hand-lettered transparent PNGs.
2. `config/asset_specs.json` — complete asset manifest documenting `asset_id`, `file_path`, `dimensions`, `has_alpha`, `layers`, `palette`, and `pose_sheet_path` (following `config/asset_specs.template.json`).

## Style-Specific Artwork Rules

### Style A — `kinetic_night`
- **Characters & Props:** High-contrast silhouettes and symbolic line art with rough, scribbled, or crayon-like stroke textures. Export with clean alpha channels (`RGBA` PNG).
- **Backgrounds:** Oversized canvases (e.g., `1920×3240` or wider) to allow smooth camera pans without hitting canvas edges; deep indigo/black gradients, sparse starfields, and dark horizon silhouettes.
- **Typography:** Bold distressed sans-serif fonts or pre-textured white lyric cutouts suitable for chromatic aberration and glow.

### Style B — `retro_dither`
- **Characters & Props:** Simple chibi/doodle proportions with intentional hand-drawn line imperfections. Supply **2–3 boil/pose variants** per shot (or a pose sheet) so frame-by-frame wobble feels organic.
- **Palette & Textures:** Strict limited indexed marker palette (black ink, cream/beige, deep red, sky blue, pastel pink, pale yellow, olive green) with 1-bit stipple/ordered dithering—no soft airbrush gradients.
- **UI Frame:** Provide a crisp retro application frame overlay (`assets/textures/retro_ui_frame.png`) when framing the inner drawing canvas.

## Procedure
1. **Audit Required Assets:** Collect every unique `asset_id` from `config/storyboard_shots.json`.
2. **Enforce Proportion & Palette Consistency:** Define shared character proportions and hex palettes per project before producing individual cutouts.
3. **Produce & Organize Assets:** Save transparent PNGs (and pose sheets/layered files where applicable) into the corresponding `assets/<category>/` folder.
4. **Write Manifest:** Populate `config/asset_specs.json` with exact relative paths, pixel dimensions, alpha flags, and notes for downstream Blender import.

## Constraints
- Prefer free/open-source 2D tools and formats (PNG with RGBA alpha, SVG, TTF/OTF).
- Do not assume paid AI image-generation APIs.
- Do not replace either reference style with generic anime or polished 3D meshes.
