---
name: composition-arrangement-analysis
description: Produce a composer- and arranger-grade breakdown of a local Music Vibe project via MCP — verifying low-confidence facts, querying notes and stem arrangement layers, authoring a composition & arrangement essay with reusable techniques, and creating voicing/bass/rhythm/re-orchestration A/B audio experiments.
---
# Music Vibe — Composition & Arrangement Analysis Workflow

Use this skill whenever the user asks for a **composition**, **songwriting**, **arranging**, **orchestration**, or **re-arrangement** analysis of a track (audio, MusicXML/MXL/MIDI score, or hybrid audio+score) in Music Vibe.

## Procedure

1. **Discover & Verify Facts**
   - Call `list_projects` to select the target `project_id` and check cached stages (`mir`, `theory`, `essay`, `storyboard`) and preferred `language` (`"en"` or `"zh"`).
   - Call `get_analysis_ir(project_id)` (or `get_essay_rubric(project_id, depth="advanced", style="composition_arrangement", language=...)`) to inspect the timeline, meter/pickup, local `key_regions`, beat-level `harmony`, `sections` (`form_letter`, `phrase_structure`, `cadence_type`), `motifs`, and `arrangement`.
   - Flag any low-confidence detections (`confidence < 0.4` on global key, key regions, meter/downbeat, or chords). If the user confirms a correction (wrong key, 3/4 meter, pickup bar, modulation region, split chord mid-bar, or shifted section boundary), persist it immediately via `apply_overrides(project_id, overrides, merge=True)` before writing.

2. **Drill Into Musical Detail**
   - Use `query_notes(project_id, start_measure, end_measure, track_role=...)` to inspect exact melody/bass/inner-voice notes, chord-tone vs. non-chord-tone (`suspension`, `anticipation`, `passing_tone`, `neighbor_tone`, `appoggiatura`, `escape_tone`) relations, and voicing intervals in key bars.
   - Use `get_arrangement_section(project_id, section_id=...)` to inspect per-section `active_layers`, `entered_layers`, `exited_layers`, `density_score`, `texture`, `energy_arc`, register ranges, and instrument `pattern_role` (`lead`, `pad`, `comping`, `ostinato`, `bass`, `groove`).
   - When audio verification is helpful (e.g., checking a breakdown, groove pocket, or transition fill), call `export_audio_excerpt(project_id, start_measure, end_measure, stem="mix"|"vocals"|"bass"|"drums"|...)` to slice a short WAV clip and inspect its RMS/spectral metrics.

3. **Author the Composition & Arrangement Breakdown**
   - Call `get_essay_rubric(project_id, depth, language, style="composition_arrangement")` and follow all required sections strictly grounded in verified IR data with exact `[[m.X]]` / `[[m.X-Y]]` citations (using `[[m.0]]` only if a pickup bar exists):
     1. **Structural & Formal Architecture** (`A`/`A'`/`B`/`C` form, phrase lengths/periods/sentences, closing cadences, key regions/modulations, climax placement)
     2. **Harmonic Engine & Voice Leading** (beat-level harmonic rhythm, inversions & bass line, secondary dominants, borrowed chords, loop lengths)
     3. **Melodic & Motivic Development** (motif transformations — exact/transposed/diatonic sequence/inversion/rhythmic variation — plus real-chord NCT craft)
     4. **Arrangement, Instrumentation & Texture** (section-by-section entries/dropouts, texture & energy curve, layer roles, register spacing)
     5. **Vocal Production & Arrangement Interaction** *(only when `vocal_analysis.present` is true)*
     6. **Reusable Composition & Arrangement Techniques** (3–5 concrete transferable techniques + actionable A/B what-if suggestions)
   - Save via `save_essay(project_id, markdown, depth, language, style="composition_arrangement")` and confirm `validation.invalid_count == 0`.

4. **Create Interactive A/B What-If Experiments**
   - Call `add_qa_comparison(...)` to audition concrete composition or arrangement alternatives directly in audio:
     - **Chord swap** (`what_if_type="chord_swap"`, `alternative_chord="Db7#11"`)
     - **Voicing contrast** (`what_if_type="voicing"`, `voicing_style="open_spread"|"shell"|"quartal"|"power"|"arpeggio"`)
     - **Bass-line rewrite** (`what_if_type="bass_line"`, `bass_pattern="whole_note"|"half_note"|"walking"|"octave_pulse"|"pedal"|"syncopated"|"none"`, optional `pedal_bass="C"`)
     - **Comping rhythm** (`what_if_type="rhythm"`, `rhythm_style="sustained_pad"|"pop_syncopated"|"jazz_swing"|"arpeggio_8th"|"bossa"|"staccato_chop"`)
     - **Re-orchestration / texture** (`what_if_type="re_orchestration"`, `arrangement_mode="bass_and_melody"|"chords_only"|"no_melody"|"octave_up"|"octave_down"`)
