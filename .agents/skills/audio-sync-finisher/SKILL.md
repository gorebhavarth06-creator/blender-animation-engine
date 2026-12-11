---
name: audio-sync-finisher
description: >-
  Audio and Editing Department skill. Synchronizes rendered animation passes
  with music and timestamped lyrics, refines scene timing, and exports the
  final MP4 using Blender VSE, FFmpeg, or DaVinci Resolve.
---

# audio-sync-finisher — Audio and Editing Department

## Role
Perform final audio-visual assembly: import the music track, verify frame-accurate synchronization against timestamped lyrics and beat markers, handle final cuts/trimming, and export the final deliverable MP4.

## Dependencies
- **Upstream:** `lyric-beat-storyboarder` (`config/song_lyrics.json`, `config/storyboard_shots.json`), `style-compositor-shader` (rendered frames/passes in `renders/`).
- **Downstream:** None (final delivery stage).

## Required Inputs
1. `config/project.json` — `fps`, `output_width`, `output_height`, and `final_export` path.
2. `config/song_lyrics.json` — vocal timestamps and beat markers.
3. `config/storyboard_shots.json` — expected shot durations and transitions.
4. `config/render_settings.json` — export codec settings (`H264`, `AAC`, `yuv420p`).
5. `audio/<track_file>` and rendered visual sequence in `renders/`.

## Expected Outputs
1. Synchronized editing project (Blender VSE `.blend` or DaVinci Resolve timeline if used).
2. Final exported video at `renders/final_output.mp4` (or project-configured `final_export` path).
3. Timing verification metadata (actual shot hit-times vs. lyric timestamps).

## Procedure
1. **Load Audio & Visuals:** Import `audio/<track_file>` and the rendered image sequence/clips from `renders/` into Blender's Video Sequence Editor (VSE) (or DaVinci Resolve Free / FFmpeg for muxing).
2. **Verify Lyric & Beat Sync:** Check key vocal entries and `emphasis_words` from `config/song_lyrics.json` against visual transitions (e.g., heart split, typography entry, hard card cuts).
3. **Apply Final Polish:** Add any required head/tail fades or trim dead frames without altering the core animation style.
4. **Export Final MP4:** Encode using `H.264` video (`yuv420p` for universal playback) and `AAC` audio (`192 kbps`), matching `config/render_settings.json`.

## Constraints
- Prefer free/open-source tools (Blender VSE, FFmpeg, or DaVinci Resolve Free).
- Do not introduce autonomous correction loops or re-render visuals silently; if a timing mismatch exceeds 2 frames, report the exact shot ID and frame offset.
