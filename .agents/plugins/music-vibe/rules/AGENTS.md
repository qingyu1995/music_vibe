# Music Vibe Analysis Grounding Rules

When authoring music theory essays, video storyboards, or Q&A chord comparisons for a Music Vibe project:

1. **Strict Symbolic Grounding**: Always fetch the project's verified `analysis.json` via `get_analysis_ir` first (and drill into bar-level notes via `query_notes`, section layers via `get_arrangement_section`, or short audio slices via `export_audio_excerpt`). Never invent keys, BPMs, bar numbers, chord symbols, or vocal timestamps that do not exist in `analysis.json`.
2. **Timeline, Harmony & Confidence Discipline**:
   - Respect `timeline.beats_per_bar` / `metadata.time_signature` (e.g. 3/4) and the pickup bar: an anacrusis is measure `0` (`is_pickup: true`) and may be cited as `[[m.0]]` only when it exists.
   - A bar can contain several chords (`beat`, `duration_beats`); describe beat-level changes ("G on beat 1, D/F# on beat 3") and skip `is_continuation` entries, which only re-state a held chord.
   - Use each chord's `key_context` (and `key_regions`) as its local key; describe modulations, secondary dominants (`secondary_target`, e.g. `V7/V`) and inversions (`V⁶`, slash bass) exactly as recorded.
   - Hedge any fact whose `confidence` is below ~0.4 (global key, key region, meter, downbeat, or chord) — e.g. "likely", "sounds like" — and never build a central argument on it. When the user confirms a correction (meter, pickup/downbeat, key regions, chord edit/split, or section boundaries), call `apply_overrides` first so `analysis.json` is re-derived deterministically.
   - When the project comes from a symbolic score (MusicXML/MXL/MIDI, standalone or paired with audio), `tracks` may contain multiple polyphonic instrument parts (`vocal`, `piano`, `guitar`, `bass`, `drums`) — use them for voicing/instrument observations rather than assuming a single monophonic lead.
   - Use `arrangement` (`energy_arc`, per-section `active_layers`/`entered_layers`/`exited_layers`/`texture`/`layer_roles`) and `category: "arrangement"` findings to ground instrumentation, breakdown, climax, and register-spacing commentary.
   - Use `sections[].form_letter`/`phrase_structure`/`cadence_type`, `motifs`, `progressions[].loop_count`, and note-level `chord_relation` (true chord/guide tones vs `suspension`, `passing_tone`, `neighbor_tone`, `appoggiatura`, `anticipation`) for form, motivic development, and melodic craft analysis.
   - For composition & arrangement breakdowns, call `get_essay_rubric(..., style="composition_arrangement")` and use `add_qa_comparison` for chord swaps, voicing contrasts (`open_spread`/`shell`/`quartal`/`power`/`arpeggio`), bass-line rewrites (`whole_note`/`half_note`/`walking`/`octave_pulse`/`pedal`/`syncopated`/`none`), comping rhythms, or re-orchestration (`bass_and_melody`/`chords_only`/`no_melody`/`octave_up`/`octave_down`) experiments.
3. **Vocal Performance Inclusion**: Whenever `vocal_analysis.present` is `true` (e.g., Modern Pop or vocal Jazz), include a dedicated **Vocal Performance Analysis** section in the essay and vocal callouts/visual focus segments in the video storyboard. Skip vocal commentary on pure instrumental tracks.
4. **4K Play-Through Storyboard Discipline**:
   - Default `video_config.resolution` to `"3840x2160"`.
   - Keep callout bodies concise (<= 22 words) and non-overlapping (at least 1.5s gap).
   - Select the most informative `visual_focus` per scene (`melody_contour`, `chord_voicing`, `rhythm_tempo`, `vocal_performance`, or `instrument_spotlight`).
5. **Save Back to Workspace**: Persist finished outputs using `save_essay` and `save_storyboard` so the local Web UI reflects updates immediately.
