# Composition & Arrangement Analysis — Workflow, Gap Analysis & Roadmap

## 1. How a composition & arrangement analysis works

A composition/arrangement analysis is only as good as the musical facts underneath it. The workflow has two parts: first **establish verified facts**, then **interpret them for a composer or arranger**.

```mermaid
flowchart LR
    IN["Input: audio, or MusicXML/MIDI if available"] --> FACT["Fact extraction: meter, downbeats, key regions, beat-level chords, stems, multi-track notes"]
    FACT --> CONF["Confidence + human check (key, chords, sections, meter)"]
    CONF --> COMP["Composition layer: form, phrase, harmony, melody, rhythm"]
    CONF --> ARR["Arrangement layer: instrumentation, texture, register, voicing, energy"]
    COMP --> SYN["Grounded write-up + takeaways + what-if A/B examples"]
    ARR --> SYN
```

**Step 1. Get the facts.** If a score or MIDI file exists, use it, because symbolic input beats transcription. Otherwise, from audio:
- Separate stems.
- Track beats **and downbeats**, and work out the meter, including pickups and meter changes.
- Recognize chords **at the beat level**, including inversions and bass motion.
- Find **local key regions**, not just one global key.
- Transcribe several tracks: melody, bass, inner voices and drums.

Every fact gets a confidence value, and low-confidence items get flagged so a person can confirm them.

**Step 2. Composition analysis**
| Dimension | What to analyze |
| :--- | :--- |
| Form | Labels based on repeated material (A/A′/B), phrase lengths (4+4, 3+3+2), hypermeter, how sections are proportioned, where the climax sits |
| Harmony | Harmonic rhythm, cadences per phrase, tonicization and secondary dominants, modulations and pivot chords, inversions and the bass line, pedal points, chromatic voice leading, borrowed chords, substitutions |
| Melody | Motifs and how they develop (sequence, inversion, rhythmic displacement, fragmentation), range and tessitura per section, how the melody relates to the harmony (chord tone vs. passing, neighbor, appoggiatura or suspension, judged against the chord's real notes), hook construction |
| Rhythm | Syncopation, anticipations, phrase rhythm, groove pattern, rhythm of the melody against the accompaniment |

**Step 3. Arrangement analysis**
| Dimension | What to analyze |
| :--- | :--- |
| Instrumentation map | Which instruments play in each section, and where they enter and drop out |
| Texture & roles | Melody, countermelody, pad, rhythmic comping, bass, percussion: who does what, and how that changes between sections |
| Register & spacing | Frequency and register spread, masking and clashes, voicing spread, doublings |
| Energy & build | Density curve, layering, transitions (fills, risers, stops, drops), dynamics arc |
| Groove | Drum pattern per section, how bass and kick lock together |

**Step 4. Write it up.** A cited analysis using `[[m.X]]` references, plus "techniques you can reuse" and reharmonization or re-arrangement suggestions with A/B audio.

---

## 2. Baseline strengths (prior to Steps 1–5)
- **Clean architecture:** one shared timeline (`MusicalIR`), a genre-profile registry, a registry of analysis passes, user overrides, an MCP server and a skill.
- **Citations are checked:** the essay step rejects `[[m.X]]` citations that don't exist (`invalid_count`), so made-up bar numbers are caught.
- **Pop/jazz harmony rules:** Roman numerals, three kinds of cadence, borrowed chords, ii–V–I, tritone substitution, backdoor dominant, neo-soul walk-downs, and naming of common progressions.
- **Vocal acoustics:** vibrato, range and dynamics.
- **Q&A comparisons:** what-if questions produce synthesized A/B audio.

---

## 3. Baseline gaps identified (prioritized)

### P0 — The musical facts were too coarse for composition analysis
| # | Gap | Where | Impact |
| :--- | :--- | :--- | :--- |
| 1 | **One chord per bar, always on beat 1** | [chords.py](../backend/src/music_vibe/mir/chords.py) | No harmonic rhythm. Two-chord bars, a ii–V inside one bar, and passing chords are lost or merged into the wrong chord. |
| 2 | **4/4 is hard-coded and there's no downbeat detection** | [rhythm_form.py](../backend/src/music_vibe/mir/rhythm_form.py), [local_runner.py](../backend/src/music_vibe/mir/local_runner.py) (`time_signature="4/4"`) | Bar 1 is simply the first detected beat, so a pickup moves every barline. 3/4, 6/8 and mixed meters aren't supported. Every `[[m.X]]` citation can be off by a beat or a bar. |
| 3 | **One global key; no modulation or tonicization** | [`KeyModePass`](../backend/src/music_vibe/theory/analyzers.py) applied the global key to every bar | A key change at the bridge or a last-chorus lift reads as chromatic chords. `KeyCenterModulationPass` is in the design doc but wasn't implemented. |
| 4 | **No secondary dominants; inversions ignored** | [`FunctionalHarmonyPass`](../backend/src/music_vibe/theory/analyzers.py) | V/V comes out as "II chromatic_color". The bass note is detected but never used in the Roman numeral (no I⁶, V⁴₃). Bass-line and pedal-point analysis aren't possible. In minor keys, V vs. v and the dorian handling are rough. |
| 5 | **Limited chord vocabulary** | `POP_QUALITIES` / `JAZZ_QUALITIES` in [chords.py](../backend/src/music_vibe/mir/chords.py) | Missing 6, m6, aug, 7sus4, 9, 11, m(maj7), power chords, N.C., and slash chords whose bass isn't a chord tone (pedals). |
| 6 | **Audio only; no score/MIDI input** | Upload in [app.py](../backend/src/music_vibe/api/app.py) accepted audio only | Composers and arrangers usually *have* a score or DAW MIDI file. That would remove most transcription error, but MusicXML/MIDI could only be exported, not imported. |
| 7 | **No confidence values in the analysis data** | [ir.py](../backend/src/music_vibe/theory/ir.py) | The writing agent treats guesses as facts and can't hedge. The 100% accuracy in the benchmarks came from **synthetic 16–20 s tracks with one chord per bar** ([bench/runner.py](../backend/src/music_vibe/bench/runner.py)). Nothing was measured on real recordings, e.g. with `mir_eval` against Isophonics/Billboard/RWC annotations. |

### P0 — Arrangement analysis was essentially missing
| # | Gap | Where | Impact |
| :--- | :--- | :--- | :--- |
| 8 | **Instrument stems are discarded** | [stems.py](../backend/src/music_vibe/mir/stems.py): `StemBundle` only had vocals/harmony/bass/drums | Even when `htdemucs_6s` ran, the guitar and piano stems were only used for a yes/no presence check. The lightweight fallback just splits frequency bands with filters, which isn't real instrument separation. |
| 9 | **No per-section instrumentation, texture or density data** | Nothing in the analysis data | The `arrangement` finding category existed in `TheoryFinding` but **no pass ever produced one**. No layering or energy curve, register map, roles, or transition detection. |
| 10 | **Transcription is one melody line** | [`LightweightF0TranscriptionRunner`](../backend/src/music_vibe/mir/transcription.py) | No bass line, inner voices, real voicings, countermelodies or drum pattern. MuScriptor is optional and its weights are non-commercial. Without multiple tracks, voicing and counterline analysis can't be grounded. |

### P1 — The theory passes were shallow for composition work
| # | Gap | Where |
| :--- | :--- | :--- |
| 11 | **Section labels are guessed from position and energy, not repetition.** Jazz labels cycled through a fixed list (`jazz_labels[idx % len]`). Repeated sections weren't linked as the same material, and there was no A/A′ similarity or phrase structure. | [rhythm_form.py](../backend/src/music_vibe/mir/rhythm_form.py) |
| 12 | **Progression detection used fixed 4-chord windows starting at index 0, 4, 8…** with exact matching. Loops that didn't start on one of those boundaries were missed, and recurring progressions weren't tracked across the song. | [`ProgressionPatternPass`](../backend/src/music_vibe/theory/analyzers.py) |
| 13 | **Melody analysis compared notes to the chord root only, ignoring chord quality.** A ♭3 over a major chord still counted as a "guide tone". No motif detection, phrase segmentation, non-chord-tone types, climax or hook analysis. It pooled all tracks together. | [`MelodicContourPass`](../backend/src/music_vibe/theory/analyzers.py) |
| 14 | **Seven passes from the design doc were unimplemented:** `GrooveDensityPass`, `PopHookFormPass`, `ChordScalePass`, `GuideTonePass`, `JazzFormPass`, `SwingSyncopationPass`, `KeyCenterModulationPass`. Hard caps (at most 3 cadences, 3 borrowed chords) also dropped findings. | [registry.py](../backend/src/music_vibe/theory/registry.py) |
| 15 | **Corrections were too narrow.** You could only change the key, BPM, a chord symbol, or a section label/focus. You couldn't move section boundaries, add or split chords, set the time signature or downbeat, or mark key regions. | [`OverridesPatch`](../backend/src/music_vibe/theory/ir.py) |

### P1 — The agent (Antigravity/MCP) side
| # | Gap |
| :--- | :--- |
| 16 | The skill and rubric were written for a **listening "theory & vocal essay"**. There was no **composition & arrangement** rubric (instrumentation, texture, development, techniques to reuse, re-arrangement suggestions). See [SKILL.md](../.agents/plugins/music-vibe/skills/music-theory-analysis/SKILL.md) and [rubrics.py](../backend/src/music_vibe/essay/rubrics.py). |
| 17 | The MCP server had only 6 tools ([server.py](../backend/src/music_vibe/mcp/server.py)). There were no tools to query notes in a bar range, get per-section stem activity or features, fetch an audio excerpt for a bar range, or edit facts. The agent **can't listen**, so in Antigravity mode everything rested on an analysis file that was coarse to begin with. |
| 18 | Q&A comparisons only covered chord swaps. They couldn't do voicing, re-orchestration or rhythm what-ifs, e.g. "what if the bass played whole notes here?" |

---

## 4. Implementation roadmap & status

1. ✅ **Get the timeline and harmony right** *(merged to `main` via PR #13)*: downbeats and meter, beat-level chord changes, inversions and bass, local key regions and secondary dominants, confidence values, and `mir_eval` scoring. Real-recording accuracy is still unmeasured until annotated audio is run through `music-vibe evaluate`. Still open: compound meters (6/8), pedal/non-chord-tone basses, relative-key modulations, and a weak lightweight vocal detector.
2. ✅ **Accept MusicXML/MIDI input** *(merged to `main` via PR #16)*: first-class `.musicxml`/`.xml`/`.mxl`/`.mid`/`.midi` ingestion (standalone or paired with audio for vocal acoustics), full polyphonic multi-instrument track preservation (fixing `MuScriptorTranscriptionRunner._parse_musicxml` too), shared beat-level chord/inversion/key-region inference, REST API + `.mvibe.zip` + `music-vibe analyze` / `evaluate --score` CLI. Ready for MuScriptor (`https://muscriptor.kyutai.org`) exports.
3. ✅ **Add arrangement data** *(merged to `main` via PR #16)*: retain all Demucs 4/6-stem outputs in `StemBundle.stem_paths`, compute per-section stem and symbolic multi-instrument activity/entries/dropouts/density/register/pattern roles (`mir/arrangement.py`, plus hybrid merge), add `ArrangementPass` emitting `category="arrangement"` findings targeting `instrument_spotlight`, and wire into `MusicalIR`, LLM fact pack, storyboard, CLI, and frontend types.
4. ✅ **Deepen composition passes** *(merged to `main` via PR #16)*: repetition-based form labels (`A`/`A'`/`B`/`C`) with phrase structure (parallel/contrasting periods, `2+2+4` sentences) and closing cadences (`FormPhrasePass`), recurring motif detection (exact, transposed, diatonic sequence, inversion, rhythmic variation via `MotifPass`), real-chord pitch-class NCT classification (`suspension`, `anticipation`, `passing_tone`, `neighbor_tone`, `appoggiatura`, `escape_tone`, `color_tension` in `MelodicContourPass`), and flexible variable-length repeating loop + phase-independent named progression detection (`ProgressionPatternPass`).
5. ✅ **Agent side** *(implemented on `feat/step5-agent-composition-tools`)*: `composition_arrangement` essay rubric & deterministic renderer (EN/ZH) + dedicated [composition-arrangement-analysis](../.agents/plugins/music-vibe/skills/composition-arrangement-analysis/SKILL.md) plugin skill, 4 new MCP tools (`query_notes`, `get_arrangement_section`, `export_audio_excerpt`, `apply_overrides` — 10 tools total), broader non-destructive `OverridesPatch` + `merge_overrides` (meter, pickup/downbeat re-gridding, key regions, chord edits/mid-bar splits/deletions, section boundaries/additions), and expanded A/B audio synthesis for voicing (`open_spread`/`shell`/`quartal`/`power`/`arpeggio`), bass-line (`whole_note`/`half_note`/`walking`/`octave_pulse`/`pedal`/`syncopated`/`none`), comping-rhythm, and re-orchestration what-ifs.
