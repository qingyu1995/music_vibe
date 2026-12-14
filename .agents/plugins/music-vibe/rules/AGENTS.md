# Music Vibe Analysis Grounding Rules

When authoring music theory essays, video storyboards, or Q&A chord comparisons for a Music Vibe project:

1. **Strict Symbolic Grounding**: Always fetch the project's verified `analysis.json` via `get_analysis_ir` first. Never invent keys, BPMs, bar numbers, chord symbols, or vocal timestamps that do not exist in `analysis.json`.
2. **Vocal Performance Inclusion**: Whenever `vocal_analysis.present` is `true` (e.g., Modern Pop or vocal Jazz), include a dedicated **Vocal Performance Analysis** section in the essay and vocal callouts/visual focus segments in the video storyboard. Skip vocal commentary on pure instrumental tracks.
3. **4K Play-Through Storyboard Discipline**:
   - Default `video_config.resolution` to `"3840x2160"`.
   - Keep callout bodies concise (<= 22 words) and non-overlapping (at least 1.5s gap).
   - Select the most informative `visual_focus` per scene (`melody_contour`, `chord_voicing`, `rhythm_tempo`, `vocal_performance`, or `instrument_spotlight`).
4. **Save Back to Workspace**: Persist finished outputs using `save_essay` and `save_storyboard` so the local Web UI reflects updates immediately.
