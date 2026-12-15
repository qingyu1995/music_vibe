"""Lightweight local MCP server (`music-vibe-mcp`) for zero-API-key Antigravity Plugin mode.

Implements JSON-RPC 2.0 stdio transport (MCP protocol) with zero extra runtime dependencies,
exposing deterministic local workspace tools so Antigravity can read verified `analysis.json`
and write grounded essays, 4K storyboards, and Q&A comparisons straight into the Web UI workspace.
"""

from __future__ import annotations

import json
import math
import sys
import uuid
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf

from music_vibe import __version__
from music_vibe.config import Settings, get_settings
from music_vibe.core.database import Database
from music_vibe.core.storage import ProjectWorkspace
from music_vibe.essay import (
    build_essay_rubric,
    build_verified_fact_pack,
    validate_and_hydrate_essay,
)
from music_vibe.profiles import default_profile_registry
from music_vibe.storyboard import (
    QAComparisonOption,
    QAComparisonSegment,
    StoryboardDraft,
    build_initial_storyboard,
    validate_storyboard,
)
from music_vibe.synth import (
    parse_chord_symbol,
    synthesize_ir_excerpt,
    synthesize_qa_comparison_audio,
)
from music_vibe.theory import (
    OverridesPatch,
    apply_overrides,
    default_analyzer_registry,
    merge_overrides,
)

MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "list_projects",
        "description": "List all local Music Vibe analysis projects and their cached pipeline stages.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "get_analysis_ir",
        "description": "Fetch the verified Canonical Musical IR (analysis.json) for a project.",
        "inputSchema": {
            "type": "object",
            "properties": {"project_id": {"type": "string"}},
            "required": ["project_id"],
        },
    },
    {
        "name": "get_essay_rubric",
        "description": (
            "Fetch the rubric, [[m.X]] citation rules, and verified fact-pack for a project. "
            "Supports style='listening' (Pop/Jazz/Vocal essay) or style='composition_arrangement' "
            "(composer/arranger breakdown with form, motifs, arrangement, and reusable techniques) in en or zh."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string"},
                "depth": {"type": "string", "enum": ["accessible", "intermediate", "advanced"]},
                "style": {"type": "string", "enum": ["listening", "composition_arrangement"]},
                "custom_focus": {"type": "string"},
                "language": {"type": "string", "enum": ["en", "zh"]},
            },
            "required": ["project_id"],
        },
    },
    {
        "name": "save_essay",
        "description": "Validate [[m.X]] citations and save a grounded Markdown music theory or composition/arrangement essay authored by Antigravity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string"},
                "markdown": {"type": "string"},
                "depth": {"type": "string"},
                "style": {"type": "string", "enum": ["listening", "composition_arrangement"]},
                "language": {"type": "string", "enum": ["en", "zh"]},
            },
            "required": ["project_id", "markdown"],
        },
    },
    {
        "name": "save_storyboard",
        "description": "Validate readability budget and save a 4K video storyboard draft (StoryboardDraft JSON) for the Web UI timeline.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string"},
                "storyboard": {"type": "object"},
            },
            "required": ["project_id", "storyboard"],
        },
    },
    {
        "name": "add_qa_comparison",
        "description": (
            "Insert a Pause-and-Compare 'What-If' Q&A segment at a measure and synthesize local Original (A) vs "
            "Alternative (B) audio clips. Supports chord swaps as well as voicing, bass-line, comping-rhythm, "
            "pedal-bass, and re-orchestration what-ifs."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string"},
                "anchor_measure": {"type": "integer", "minimum": 1},
                "question": {"type": "string"},
                "explanation": {"type": "string"},
                "alternative_chord": {"type": "string"},
                "what_if_type": {
                    "type": "string",
                    "enum": ["chord_swap", "voicing", "bass_line", "rhythm", "re_orchestration"],
                },
                "voicing_style": {
                    "type": "string",
                    "enum": ["default", "close", "open_spread", "shell", "quartal", "power", "arpeggio"],
                },
                "bass_pattern": {
                    "type": "string",
                    "enum": ["default", "whole_note", "half_note", "walking", "octave_pulse", "pedal", "syncopated", "none"],
                },
                "rhythm_style": {
                    "type": "string",
                    "enum": ["default", "sustained_pad", "pop_syncopated", "jazz_swing", "arpeggio_8th", "bossa", "staccato_chop"],
                },
                "arrangement_mode": {
                    "type": "string",
                    "enum": ["default", "full", "no_melody", "bass_and_melody", "chords_only", "octave_up", "octave_down"],
                },
                "pedal_bass": {"type": "string"},
                "language": {"type": "string", "enum": ["en", "zh"]},
            },
            "required": ["project_id", "anchor_measure", "question", "explanation"],
        },
    },
    {
        "name": "query_notes",
        "description": (
            "Query transcribed or symbolic notes and overlapping beat-level chords within a measure range, "
            "optionally filtered by track_role or instrument, including chord-tone / non-chord-tone classifications."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string"},
                "start_measure": {"type": "integer", "minimum": 0},
                "end_measure": {"type": "integer", "minimum": 0},
                "track_role": {"type": "string"},
                "instrument": {"type": "string"},
                "include_drums": {"type": "boolean"},
            },
            "required": ["project_id", "start_measure", "end_measure"],
        },
    },
    {
        "name": "get_arrangement_section",
        "description": (
            "Inspect per-section instrumentation, active/entered/exited layers, density, texture, energy arc, "
            "register ranges, instrument roles, form/phrase metadata, motifs, and available Demucs stem files."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string"},
                "section_id": {"type": "string"},
                "section_label": {"type": "string"},
                "measure": {"type": "integer", "minimum": 0},
            },
            "required": ["project_id"],
        },
    },
    {
        "name": "export_audio_excerpt",
        "description": (
            "Export a WAV audio excerpt for a measure range from the mix or an isolated Demucs stem "
            "(or synthesize from symbolic IR when no audio exists) and return acoustic diagnostics (RMS, peak, centroid)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string"},
                "start_measure": {"type": "integer", "minimum": 0},
                "end_measure": {"type": "integer", "minimum": 0},
                "stem": {
                    "type": "string",
                    "description": "Audio layer: 'mix' (default) or stem name ('vocals', 'bass', 'drums', 'guitar', 'piano', 'other', 'harmony').",
                },
            },
            "required": ["project_id", "start_measure", "end_measure"],
        },
    },
    {
        "name": "apply_overrides",
        "description": (
            "Apply non-destructive musical fact corrections (global_key, bpm_global, time_signature, pickup_beats, "
            "downbeat_offset_sec, key_regions, chord edits/additions/splits/deletions, section boundaries/labels) "
            "and immediately re-run symbolic theory passes so analysis.json reflects verified facts."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string"},
                "overrides": {"type": "object"},
                "merge": {"type": "boolean"},
                "regenerate_storyboard": {"type": "boolean"},
            },
            "required": ["project_id", "overrides"],
        },
    },
]


def _audio_diagnostics(samples: np.ndarray, sr: int) -> dict[str, float]:
    """Compute lightweight RMS dBFS, peak dBFS, and spectral centroid Hz for an excerpt."""
    if samples.size == 0:
        return {"rms_db": -96.0, "peak_db": -96.0, "spectral_centroid_hz": 0.0}
    mono = samples.mean(axis=1) if samples.ndim == 2 else samples
    mono = mono.astype(np.float64)
    rms = float(np.sqrt(np.mean(mono * mono)))
    peak = float(np.max(np.abs(mono)))
    rms_db = round(20.0 * math.log10(max(rms, 1e-5)), 2)
    peak_db = round(20.0 * math.log10(max(peak, 1e-5)), 2)

    # Simple FFT spectral centroid on a Hann-windowed slice
    n_fft = min(len(mono), 16384)
    if n_fft < 64:
        return {"rms_db": rms_db, "peak_db": peak_db, "spectral_centroid_hz": 0.0}
    win = np.hanning(n_fft)
    mag = np.abs(np.fft.rfft(mono[:n_fft] * win))
    freqs = np.fft.rfftfreq(n_fft, d=1.0 / max(sr, 1))
    mag_sum = float(np.sum(mag))
    centroid = round(float(np.sum(freqs * mag) / mag_sum), 1) if mag_sum > 1e-8 else 0.0
    return {"rms_db": rms_db, "peak_db": peak_db, "spectral_centroid_hz": centroid}


class MusicVibeMCPServer:
    """Deterministic MCP tool dispatcher operating directly on local SQLite + workspace files."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.db = Database(self.settings.db_path)

    def _workspace(self, project_id: str) -> ProjectWorkspace:
        return ProjectWorkspace(self.settings.projects_dir / project_id)

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if name == "list_projects":
            projects = [p.model_dump() for p in self.db.list_projects()]
            return {"projects": projects}

        if name == "get_analysis_ir":
            project_id = str(arguments["project_id"])
            ir = self._workspace(project_id).load_analysis()
            if ir is None:
                raise ValueError(f"No analysis.json found for project '{project_id}'. Run MIR analysis first.")
            return ir.model_dump()

        if name == "get_essay_rubric":
            project_id = str(arguments["project_id"])
            ir = self._workspace(project_id).load_analysis()
            if ir is None:
                raise ValueError(f"No analysis.json found for project '{project_id}'. Run MIR analysis first.")
            profile = default_profile_registry.get(ir.metadata.genre_profile)
            depth = str(arguments.get("depth") or "intermediate")
            style = str(arguments.get("style") or "listening")
            custom_focus = arguments.get("custom_focus")
            proj = self.db.get_project(project_id)
            language = str(arguments.get("language") or (proj.language if proj else "en"))
            return {
                "rubric": build_essay_rubric(
                    ir,
                    profile,
                    depth=depth,
                    custom_focus=custom_focus,
                    language=language,
                    style=style,
                ),
                "fact_pack": build_verified_fact_pack(ir, profile),
            }

        if name == "save_essay":
            project_id = str(arguments["project_id"])
            markdown = str(arguments["markdown"])
            depth = str(arguments.get("depth") or "intermediate")
            style = str(arguments.get("style") or "listening")
            proj = self.db.get_project(project_id)
            inferred_zh = any("\u4e00" <= ch <= "\u9fff" for ch in markdown[:400])
            language = str(arguments.get("language") or ("zh" if inferred_zh else (proj.language if proj else "en")))
            ws = self._workspace(project_id)
            ws.save_essay(
                markdown,
                depth=depth,
                provider="antigravity_plugin",
                language=language,
                style=style,
            )
            self.db.update_project(project_id, completed_stages=ws.detected_cached_stages())
            ir = ws.load_analysis()
            validation = None
            if ir is not None:
                hydrated = validate_and_hydrate_essay(
                    markdown,
                    ir,
                    project_id=project_id,
                    depth=depth,
                    provider="antigravity_plugin",
                    language=language,
                    max_excerpts=0,
                )
                validation = hydrated.validation.model_dump()
            return {"saved": True, "project_id": project_id, "style": style, "length": len(markdown), "validation": validation}

        if name == "save_storyboard":
            project_id = str(arguments["project_id"])
            draft = StoryboardDraft.model_validate(arguments["storyboard"])
            ws = self._workspace(project_id)
            ws.save_storyboard(draft)
            self.db.update_project(project_id, completed_stages=ws.detected_cached_stages())
            ir = ws.load_analysis()
            report = validate_storyboard(draft, ir).model_dump() if ir is not None else None
            return {
                "saved": True,
                "project_id": project_id,
                "scenes": len(draft.scenes),
                "callouts": len(draft.callouts),
                "validation": report,
            }

        if name == "add_qa_comparison":
            project_id = str(arguments["project_id"])
            anchor_measure = int(arguments["anchor_measure"])
            question = str(arguments["question"])
            explanation = str(arguments["explanation"])
            alt_arg = arguments.get("alternative_chord")
            voicing_style = str(arguments.get("voicing_style") or "default")
            bass_pattern = str(arguments.get("bass_pattern") or "default")
            rhythm_style = str(arguments.get("rhythm_style") or "default")
            arrangement_mode = str(arguments.get("arrangement_mode") or "default")
            pedal_bass = str(arguments["pedal_bass"]) if arguments.get("pedal_bass") else None
            what_if_type = arguments.get("what_if_type")

            proj = self.db.get_project(project_id)
            lang = str(arguments.get("language") or (proj.language if proj else "en"))
            is_zh = lang.lower().startswith("zh") or any("\u4e00" <= ch <= "\u9fff" for ch in question + explanation)
            ws = self._workspace(project_id)
            ir = ws.load_analysis()
            draft = ws.load_storyboard()
            if ir is None:
                raise ValueError(f"No analysis.json found for project '{project_id}'. Run MIR analysis first.")
            if draft is None:
                profile = default_profile_registry.get(ir.metadata.genre_profile)
                draft = build_initial_storyboard(ir, profile, language="zh" if is_zh else "en")

            chord = next((c for c in ir.harmony if c.measure == anchor_measure), ir.harmony[0] if ir.harmony else None)
            orig_symbol = chord.symbol if chord else "C"
            alt_symbol = str(alt_arg).strip() if alt_arg and str(alt_arg).strip() else orig_symbol

            if not what_if_type:
                if alt_symbol != orig_symbol:
                    what_if_type = "chord_swap"
                elif arrangement_mode != "default":
                    what_if_type = "re_orchestration"
                elif bass_pattern != "default" or pedal_bass:
                    what_if_type = "bass_line"
                elif voicing_style != "default":
                    what_if_type = "voicing"
                elif rhythm_style != "default":
                    what_if_type = "rhythm"
                else:
                    what_if_type = "chord_swap"

            _, orig_pcs, _ = parse_chord_symbol(orig_symbol)
            _, alt_pcs, _ = parse_chord_symbol(alt_symbol)
            tags = [
                t
                for t in (
                    f"voicing={voicing_style}" if voicing_style != "default" else "",
                    f"bass={bass_pattern}" if bass_pattern != "default" else "",
                    f"pedal={pedal_bass}" if pedal_bass else "",
                    f"rhythm={rhythm_style}" if rhythm_style != "default" else "",
                    f"arrangement={arrangement_mode}" if arrangement_mode != "default" else "",
                )
                if t
            ]
            alt_suffix = f" ({', '.join(tags)})" if tags else ""
            qa = QAComparisonSegment(
                id=f"qa_{uuid.uuid4().hex[:8]}",
                anchor_measure=anchor_measure,
                trigger_sec=chord.start_sec if chord else 0.0,
                what_if_type=what_if_type,  # type: ignore[arg-type]
                question=question,
                explanation=explanation,
                original=QAComparisonOption(
                    label=f"{'原版 (A)' if is_zh else 'Original (A)'}: {orig_symbol}",
                    chord_symbol=orig_symbol,
                    pitch_classes=chord.pitch_classes if chord and chord.pitch_classes else orig_pcs,
                ),
                alternative=QAComparisonOption(
                    label=f"{'对比方案 (B)' if is_zh else 'Alternative (B)'}: {alt_symbol}{alt_suffix}",
                    chord_symbol=alt_symbol,
                    pitch_classes=alt_pcs,
                    voicing_style=voicing_style,  # type: ignore[arg-type]
                    bass_pattern=bass_pattern,  # type: ignore[arg-type]
                    rhythm_style=rhythm_style,  # type: ignore[arg-type]
                    arrangement_mode=arrangement_mode,  # type: ignore[arg-type]
                    pedal_bass=pedal_bass,
                ),
            )
            qa = synthesize_qa_comparison_audio(ir, qa, ws.qa_audio_dir)
            draft.qa_comparisons.append(qa)
            ws.save_storyboard(draft)
            return {"saved": True, "project_id": project_id, "qa_comparison": qa.model_dump()}

        if name == "query_notes":
            project_id = str(arguments["project_id"])
            start_m = int(arguments["start_measure"])
            end_m = max(start_m, int(arguments["end_measure"]))
            role_filter = str(arguments["track_role"]).strip().lower() if arguments.get("track_role") else None
            inst_filter = str(arguments["instrument"]).strip().lower() if arguments.get("instrument") else None
            include_drums = bool(arguments.get("include_drums", False))

            ir = self._workspace(project_id).load_analysis()
            if ir is None:
                raise ValueError(f"No analysis.json found for project '{project_id}'. Run MIR analysis first.")

            m_map = {m.number: m for m in ir.timeline.measures}
            t_start = m_map[start_m].start_sec if start_m in m_map else 0.0
            t_end = m_map[end_m].end_sec if end_m in m_map else ir.metadata.duration_sec

            chords = [
                {
                    "id": c.id,
                    "measure": c.measure,
                    "beat": c.beat,
                    "duration_beats": c.duration_beats,
                    "symbol": c.symbol,
                    "bass": c.bass,
                    "inversion": c.inversion,
                    "roman_numeral": c.roman_numeral,
                    "function": c.function,
                    "secondary_target": c.secondary_target,
                    "key_context": c.key_context,
                    "confidence": c.confidence,
                }
                for c in ir.harmonic_events()
                if start_m <= c.measure <= end_m
            ]

            tracks_out: list[dict[str, Any]] = []
            for tr in ir.tracks:
                if tr.role == "drums" and not include_drums and role_filter != "drums":
                    continue
                if role_filter and tr.role.lower() != role_filter:
                    continue
                if inst_filter and inst_filter not in tr.instrument.lower():
                    continue
                notes = [n for n in tr.notes if start_m <= n.measure <= end_m]
                if not notes:
                    continue
                rel_counts: dict[str, int] = {}
                for n in notes:
                    key = n.chord_relation or "unclassified"
                    rel_counts[key] = rel_counts.get(key, 0) + 1
                low_n = min(notes, key=lambda n: n.midi)
                high_n = max(notes, key=lambda n: n.midi)
                tracks_out.append(
                    {
                        "id": tr.id,
                        "role": tr.role,
                        "instrument": tr.instrument,
                        "note_count": len(notes),
                        "pitch_range": {"low": low_n.pitch_name, "high": high_n.pitch_name},
                        "chord_relation_counts": rel_counts,
                        "notes": [
                            {
                                "id": n.id,
                                "measure": n.measure,
                                "beat": n.beat,
                                "duration_beats": n.duration_beats,
                                "midi": n.midi,
                                "pitch_name": n.pitch_name,
                                "chord_relation": n.chord_relation,
                                "start_sec": n.start_sec,
                                "end_sec": n.end_sec,
                            }
                            for n in notes
                        ],
                    }
                )

            return {
                "project_id": project_id,
                "measure_range": [start_m, end_m],
                "time_range": [t_start, t_end],
                "harmony": chords,
                "tracks": tracks_out,
            }

        if name == "get_arrangement_section":
            project_id = str(arguments["project_id"])
            sec_id_q = str(arguments["section_id"]).strip() if arguments.get("section_id") else None
            sec_lbl_q = str(arguments["section_label"]).strip().lower() if arguments.get("section_label") else None
            measure_q = int(arguments["measure"]) if arguments.get("measure") is not None else None

            ws = self._workspace(project_id)
            ir = ws.load_analysis()
            if ir is None:
                raise ValueError(f"No analysis.json found for project '{project_id}'. Run MIR analysis first.")

            stems_dir = ws.mir_dir / "stems"
            available_stems = sorted(p.stem for p in stems_dir.glob("*.wav")) if stems_dir.exists() else []
            sec_info_by_id = {s.id: s for s in ir.sections}
            arr_by_id = {a.section_id: a for a in ir.arrangement.sections}

            # Build unified section list covering both IR sections and arrangement sections
            all_ids: list[str] = [s.id for s in ir.sections]
            for a in ir.arrangement.sections:
                if a.section_id not in sec_info_by_id:
                    all_ids.append(a.section_id)

            sections_out: list[dict[str, Any]] = []
            for sid in all_ids:
                s_info = sec_info_by_id.get(sid)
                a_info = arr_by_id.get(sid)
                label = s_info.label if s_info else (a_info.section_label if a_info else sid)
                m_range = (
                    (s_info.start_measure, s_info.end_measure)
                    if s_info
                    else (a_info.measure_range if a_info else (1, 1))
                )
                if sec_id_q and sid != sec_id_q:
                    continue
                if sec_lbl_q and sec_lbl_q not in label.lower():
                    continue
                if measure_q is not None and not (m_range[0] <= measure_q <= m_range[1]):
                    continue

                sec_motifs = [
                    {
                        "id": m.id,
                        "label": m.label,
                        "occurrences_in_section": [
                            o.model_dump()
                            for o in m.occurrences
                            if o.measure_range[0] <= m_range[1] and o.measure_range[1] >= m_range[0]
                        ],
                    }
                    for m in ir.motifs
                    if any(o.measure_range[0] <= m_range[1] and o.measure_range[1] >= m_range[0] for o in m.occurrences)
                ]
                sec_findings = [
                    f.model_dump()
                    for f in ir.theory_findings
                    if f.category in {"arrangement", "form"}
                    and f.measure_range[0] <= m_range[1]
                    and f.measure_range[1] >= m_range[0]
                ]
                sections_out.append(
                    {
                        "section_id": sid,
                        "label": label,
                        "measure_range": list(m_range),
                        "form_letter": s_info.form_letter if s_info else "",
                        "phrase_structure": s_info.phrase_structure if s_info else None,
                        "cadence_type": s_info.cadence_type if s_info else None,
                        "repeats_section_id": s_info.repeats_section_id if s_info else None,
                        "arrangement": a_info.model_dump() if a_info else None,
                        "motifs": sec_motifs,
                        "findings": sec_findings,
                    }
                )

            return {
                "project_id": project_id,
                "source": ir.arrangement.source,
                "detected_roles": ir.arrangement.detected_roles,
                "energy_arc": ir.arrangement.energy_arc,
                "available_stems": available_stems,
                "layers_overall": [ly.model_dump() for ly in ir.arrangement.layers_overall],
                "sections": sections_out,
            }

        if name == "export_audio_excerpt":
            project_id = str(arguments["project_id"])
            start_m = int(arguments["start_measure"])
            end_m = max(start_m, int(arguments["end_measure"]))
            stem = str(arguments.get("stem") or "mix").strip().lower()
            safe_stem = "".join(ch for ch in stem if ch.isalnum() or ch in "_-") or "mix"

            ws = self._workspace(project_id)
            ir = ws.load_analysis()
            if ir is None:
                raise ValueError(f"No analysis.json found for project '{project_id}'. Run MIR analysis first.")

            m_map = {m.number: m for m in ir.timeline.measures}
            bpb = max(ir.timeline.beats_per_bar, 1)
            bar_sec = (60.0 / max(ir.metadata.bpm_global, 40.0)) * bpb
            start_sec = m_map[start_m].start_sec if start_m in m_map else max(0.0, (start_m - 1) * bar_sec)
            end_sec = (
                m_map[end_m].end_sec
                if end_m in m_map
                else start_sec + max(1, end_m - start_m + 1) * bar_sec
            )
            dur_sec = max(0.25, min(end_sec - start_sec, 60.0))
            end_sec = round(start_sec + dur_sec, 3)

            ws.excerpts_dir.mkdir(parents=True, exist_ok=True)
            dest = ws.excerpts_dir / f"m{start_m}_{end_m}_{safe_stem}.wav"

            # Resolve real audio source (stem or mix) if available on disk
            src_path: Path | None = None
            source_kind = "synthesized_ir"
            if safe_stem != "mix":
                cand = ws.mir_dir / "stems" / f"{safe_stem}.wav"
                if cand.exists():
                    src_path = cand
                    source_kind = "audio_stem"
            else:
                norm = ws.mir_dir / "normalized_stereo.wav"
                proj = self.db.get_project(project_id)
                orig = ws.get_audio_path(proj.audio_filename) if proj else None
                if norm.exists():
                    src_path = norm
                    source_kind = "audio_mix"
                elif orig is not None:
                    src_path = orig
                    source_kind = "audio_mix"

            if src_path is not None:
                try:
                    info = sf.info(str(src_path))
                    sr = int(info.samplerate)
                    start_frame = max(0, round(start_sec * sr))
                    n_frames = max(1, round(dur_sec * sr))
                    data, sr = sf.read(str(src_path), start=start_frame, frames=n_frames, dtype="float32")
                except (RuntimeError, OSError, sf.SoundFileError):
                    import librosa

                    data, sr = librosa.load(str(src_path), sr=22050, offset=start_sec, duration=dur_sec, mono=False)
                    if data.ndim == 2:
                        data = data.T
                sf.write(str(dest), data, sr, subtype="PCM_16")
                diag = _audio_diagnostics(np.asarray(data), sr)
                actual_dur = round(len(data) / max(sr, 1), 3)
            else:
                _, start_sec, end_sec = synthesize_ir_excerpt(
                    ir,
                    start_m,
                    end_m,
                    dest,
                    track_role=None if safe_stem == "mix" else safe_stem,
                )
                data, sr = sf.read(str(dest), dtype="float32")
                diag = _audio_diagnostics(np.asarray(data), sr)
                actual_dur = round(len(data) / max(sr, 1), 3)

            return {
                "project_id": project_id,
                "file_path": str(dest),
                "relative_path": f"excerpts/{dest.name}",
                "source": source_kind,
                "stem": safe_stem,
                "measure_range": [start_m, end_m],
                "start_sec": round(start_sec, 3),
                "end_sec": round(end_sec, 3),
                "duration_sec": actual_dur,
                "sample_rate": sr,
                **diag,
            }

        if name == "apply_overrides":
            project_id = str(arguments["project_id"])
            incoming = OverridesPatch.model_validate(arguments["overrides"])
            merge_flag = bool(arguments.get("merge", True))
            regen_sb = bool(arguments.get("regenerate_storyboard", False))

            ws = self._workspace(project_id)
            base_ir = ws.load_raw_ir() or ws.load_analysis()
            if base_ir is None:
                raise ValueError(f"No raw or analyzed IR found for project '{project_id}'. Run MIR analysis first.")

            if incoming.genre_profile and not default_profile_registry.has(incoming.genre_profile):
                raise ValueError(f"Unknown genre profile: {incoming.genre_profile}")

            effective = merge_overrides(ws.load_overrides(), incoming) if merge_flag else incoming
            ws.save_overrides(effective)
            ws.clear_notation_cache()

            patched = apply_overrides(base_ir, effective)
            profile = default_profile_registry.get(patched.metadata.genre_profile)
            pass_results = default_analyzer_registry.run_all(patched, profile)
            ws.save_analysis(patched)

            if effective.genre_profile:
                self.db.update_project(project_id, genre_profile=effective.genre_profile)
            self.db.update_project(project_id, completed_stages=ws.detected_cached_stages())

            if regen_sb:
                existing_sb = ws.load_storyboard()
                proj = self.db.get_project(project_id)
                sb_lang = (
                    existing_sb.video_config.language
                    if existing_sb is not None
                    else (proj.language if proj else "en")
                )
                fresh_sb = build_initial_storyboard(patched, profile, language=sb_lang)
                if existing_sb is not None:
                    fresh_sb.video_config = existing_sb.video_config
                    fresh_sb.qa_comparisons = existing_sb.qa_comparisons
                ws.save_storyboard(fresh_sb)

            return {
                "applied": True,
                "project_id": project_id,
                "merged": merge_flag,
                "global_key": patched.metadata.global_key.label,
                "bpm_global": patched.metadata.bpm_global,
                "time_signature": patched.metadata.time_signature,
                "pickup_beats": patched.timeline.pickup_beats,
                "genre_profile": patched.metadata.genre_profile,
                "key_regions_count": len(patched.key_regions),
                "chords_count": len(patched.harmonic_events()),
                "sections_count": len(patched.sections),
                "motifs_count": len(patched.motifs),
                "findings_count": len(patched.theory_findings),
                "passes_run": [r.pass_id for r in pass_results if not r.skipped],
            }

        raise ValueError(f"Unknown MCP tool: {name}")

    def handle_request(self, request: dict[str, Any]) -> dict[str, Any] | None:
        method = request.get("method")
        req_id = request.get("id")
        params = request.get("params") or {}

        if method == "notifications/initialized":
            return None

        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "serverInfo": {"name": "music-vibe-mcp", "version": __version__},
                    "capabilities": {"tools": {}},
                },
            }

        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": MCP_TOOLS}}

        if method == "tools/call":
            try:
                tool_name = params.get("name", "")
                tool_args = params.get("arguments") or {}
                output = self.call_tool(tool_name, tool_args)
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps(output, indent=2)}],
                        "isError": False,
                    },
                }
            except Exception as exc:  # noqa: BLE001
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": f"Error: {exc}"}],
                        "isError": True,
                    },
                }

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }


def main() -> None:
    """Stdio JSON-RPC loop for Antigravity MCP host."""
    server = MusicVibeMCPServer()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        resp = server.handle_request(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
