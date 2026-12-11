# Autonomous Animation Studio

A modular, open-source 2D lyric-animation production architecture built around **Blender** (Grease Pencil, Compositor, Video Sequence Editor, Python `bpy`) and five specialized AI skills.

## Supported Visual Styles

| Style Profile | ID | Core Aesthetic | Motion & Transitions | Primary Target |
| :--- | :--- | :--- | :--- | :--- |
| **Style A — Kinetic Night** | `kinetic_night` | Scribbled/crayon silhouettes, night sky gradients, glowing line art, distressed kinetic typography | Smooth Bezier camera pans & typography + 2-frame scribble boil | **First Production Target** |
| **Style B — Retro Dither** | `retro_dither` | Hand-drawn chibi/doodle art, 1-bit ordered dithering, limited marker palette, fixed retro UI frame | Locked camera, hard cuts, stepped 8–12 fps frame-by-frame line boil | Supported |

---

## Project Directory Structure

```text
blender animation/
├── .agents/skills/
│   ├── lyric-beat-storyboarder/SKILL.md
│   ├── stylized-2d-asset-designer/SKILL.md
│   ├── grease-pencil-boil-animator/SKILL.md
│   ├── style-compositor-shader/SKILL.md
│   └── audio-sync-finisher/SKILL.md
├── assets/
│   ├── characters/
│   ├── backgrounds/
│   ├── props/
│   ├── textures/
│   └── typography/
├── audio/
├── config/
│   ├── project.template.json
│   ├── song_lyrics.template.json
│   ├── storyboard_shots.template.json
│   ├── asset_specs.template.json
│   ├── animation_instructions.template.json
│   └── render_settings.template.json
├── projects/
├── references/
├── renders/
├── scripts/
└── README.md
```

---

## Skill Pipeline & Dependency Graph

```text
[1. lyric-beat-storyboarder]
    ├── produces: config/song_lyrics.json, config/storyboard_shots.json
    ▼
[2. stylized-2d-asset-designer]
    ├── produces: assets/* (RGBA PNGs, pose sheets, fonts), config/asset_specs.json
    ▼
[3. grease-pencil-boil-animator]
    ├── produces: config/animation_instructions.json, scripts/*.py, projects/*.blend
    ▼
[4. style-compositor-shader]
    ├── produces: config/render_settings.json, compositor presets, renders/*
    ▼
[5. audio-sync-finisher]  ◄── also reads config/song_lyrics.json & config/storyboard_shots.json
    └── produces: renders/final_output.mp4, timing verification metadata
```

### Skill Responsibilities Summary
1. **`lyric-beat-storyboarder`** (Direction): Parses audio metadata & timestamped lyrics, maps emotional shifts to visual metaphors, and outputs frame-accurate shot lists.
2. **`stylized-2d-asset-designer`** (Artwork): Produces transparent 2D character cutouts, pose sheets, oversized/card backgrounds, symbolic props, textures, and typography manifests.
3. **`grease-pencil-boil-animator`** (Animation): Imports assets into Blender, rigs Grease Pencil `Noise`/`Build` modifiers, animates 2D cameras and typography, and automates setup via modular `bpy` scripts.
4. **`style-compositor-shader`** (VFX): Applies `kinetic_night` post-processing (Fog Glow, chromatic aberration, film grain) or `retro_dither` low-res nearest-neighbor + Bayer dithering.
5. **`audio-sync-finisher`** (Audio & Editing): Syncs rendered sequences with music/lyrics in Blender VSE (or FFmpeg / DaVinci Resolve Free) and exports the final H.264/AAC MP4.

---

## Shared Communication System (`config/*.template.json`)

All skills communicate through standardized JSON contracts in `config/`:
- `project.template.json` — Master project settings, `style_profile` selector, resolution, FPS, and canonical file paths.
- `song_lyrics.template.json` — Track BPM/duration, beat markers, and emotion/energy-tagged lyric timestamps.
- `storyboard_shots.template.json` — Shot boundaries (`start_frame`–`end_frame`), camera moves, transitions, and required `asset_id`s.
- `asset_specs.template.json` — Asset registry linking every `asset_id` to its file path, dimensions, alpha flag, layers, and palette.
- `animation_instructions.template.json` — Blender scene setup, Z-depth layering, boil parameters, camera keyframes, and Grease Pencil modifiers.
- `render_settings.template.json` — Preset configurations for both `kinetic_night` and `retro_dither` plus MP4 export parameters.

---

## Current Status & Prerequisites for Next Phase
- **Completed:** Directory structure, 5 specialized `SKILL.md` definitions, 6 shared JSON templates, and architecture documentation.
- **Pending Next Steps (awaiting approval):**
  - Installing Blender (4.x+) and verifying CLI/Python (`bpy`) execution.
  - Configuring Blender MCP integration (if desired).
  - Authoring reusable `scripts/*.py` Blender automation modules.
  - Preparing Style A (`kinetic_night`) production assets and test renders.
