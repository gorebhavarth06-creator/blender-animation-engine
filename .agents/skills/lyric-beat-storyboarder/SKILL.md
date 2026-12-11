---
name: lyric-beat-storyboarder
description: >-
  Direction Department skill. Analyses songs, timestamped lyrics, emotional shifts,
  and vocal/beat moments to produce structured storyboards for Kinetic Night
  and Retro Dither 2D lyric animations.
---

# lyric-beat-storyboarder — Direction Department

## Role
Translate a song's audio structure and timestamped lyrics into a concrete, shot-by-shot visual storyboard tailored to either **Style A (`kinetic_night`)** or **Style B (`retro_dither`)**.

## Dependencies
- **Upstream:** None (pipeline entry point).
- **Downstream:** `stylized-2d-asset-designer`, `grease-pencil-boil-animator`, `audio-sync-finisher`.

## Required Inputs
1. `config/project.json` (from `config/project.template.json`) — target `style_profile`, `fps`, and `canvas` dimensions.
2. `audio/<track_file>` — source audio track.
3. Timestamped lyrics (`.srt`, `.lrc`, or pre-populated `config/song_lyrics.json`).
4. Optional visual references in `references/`.

## Expected Outputs
1. `config/song_lyrics.json` — structured track metadata, beat markers, and emotion/energy-tagged lyric lines (following `config/song_lyrics.template.json`).
2. `config/storyboard_shots.json` — ordered shot list with exact frame ranges, visual metaphors, camera instructions, transitions, animation mode, and required asset IDs (following `config/storyboard_shots.template.json`).

## Style-Specific Direction Rules

### Style A — `kinetic_night`
- **Pacing & Camera:** Continuous, drifting 2D camera pans/tilts (`pan_up`, `drift_diagonal`, `slow_zoom`) bridging adjacent shots.
- **Visual Metaphors:** Silhouettes, nocturnal celestial motifs (stars, crescent moon, glowing orbs, clocks), and symbolic splits/transitions.
- **Typography:** Distressed sans-serif kinetic typography cues synchronized to vocal entries and emphasis words.
- **Animation Mode:** `"smooth"` (Bezier keyframed transforms) paired with subtle 2-frame scribble/line boil on hand-drawn elements.

### Style B — `retro_dither`
- **Pacing & Camera:** Locked, static camera (`"static"`) with **hard cuts** between visual cards/scenes.
- **Visual Metaphors:** Expressive chibi/doodle character vignettes (sleeping, hugging, shrugging, open books, literal visual puns) framed inside a fixed retro UI border.
- **Typography:** Hand-lettered marker text cues integrated directly into each card's composition, accented by flat highlighter blocks.
- **Animation Mode:** `"stepped"` (constant interpolation, 8–12 fps effective cadence, 2–3 frame line boil).

## Procedure
1. **Parse Audio & Lyrics:** Read `config/project.json` and the lyric source. Populate `config/song_lyrics.json` with `start_time`, `end_time`, `emotion`, `energy` (`0.0`–`1.0`), and `emphasis_words`.
2. **Segment into Shots:** Group lyric phrases into discrete shots (`SHOT_001`, `SHOT_002`, ...) and convert timestamps to exact integer frames (`round(time * fps) + 1`).
3. **Design Visual Metaphors:** Assign a clear, single focal metaphor per shot—avoid clutter or generic anime/3D tropes.
4. **Assign Assets & Cues:** List deterministic `asset_id`s (`BG_*`, `CHAR_*`, `PROP_*`, `TEX_*`, `TYPE_*`) in `required_assets` and specify `camera`, `transitions`, and `typography_cue`.
5. **Validate Schema:** Confirm all `shot_id`s, `lyric_id`s, and `asset_id`s are unique and match `config/storyboard_shots.template.json`.

## Constraints
- Use only free/open-source metadata tools (e.g., `ffprobe` or Python standard library) when inspecting audio duration/BPM; do not assume paid APIs.
- Do not generate artwork or Blender files in this skill.
