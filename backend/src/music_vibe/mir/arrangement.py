"""Per-section arrangement analysis from audio stems (Demucs/HPSS) and/or symbolic tracks.

Computes per-section instrument/stem activity, entries & dropouts, texture density,
register spread, and accompaniment pattern roles so downstream `ArrangementPass`,
essays, and 4K visualizers can speak concretely about instrumentation and energy arc.
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Literal

import librosa
import numpy as np

from music_vibe.mir.stems import StemBundle
from music_vibe.theory.ir import (
    ArrangementAnalysis,
    InstrumentLayerSummary,
    MeasureInfo,
    SectionArrangement,
    SectionInfo,
    TrackNotes,
)
from music_vibe.theory.music_utils import midi_to_pitch_name

_SILENCE_DB = -45.0
_SILENCE_RMS = 10.0 ** (_SILENCE_DB / 20.0)


def _rms_to_db(rms: float) -> float:
    return round(float(20.0 * np.log10(max(rms, 1e-6))), 1)


def _classify_stem_pattern(role: str, onset_per_bar: float, activity: float) -> str:
    r = role.lower()
    if r in {"vocals", "vocal"}:
        return "lead_vocal" if activity >= 0.25 else "sparse_vocal"
    if r == "drums":
        if onset_per_bar >= 3.5:
            return "rhythmic_groove"
        return "sparse_percussion"
    if r == "bass":
        if onset_per_bar >= 3.5:
            return "active_bassline"
        return "root_pulse"
    if onset_per_bar >= 3.5:
        return "rhythmic_comping"
    return "pad_sustained"


def _classify_symbolic_pattern(
    role: str,
    notes_per_bar: float,
    onsets_per_bar: float,
    polyphony_avg: float,
) -> str:
    r = role.lower()
    if r == "vocal":
        return "lead_vocal"
    if r == "drums":
        return "rhythmic_groove" if onsets_per_bar >= 2.5 else "sparse_percussion"
    if r == "bass":
        if onsets_per_bar >= 3.5:
            return "walking_bass"
        if onsets_per_bar >= 1.8:
            return "active_bassline"
        return "root_anchor"
    if r in {"piano", "guitar", "harmony"}:
        if onsets_per_bar <= 1.6:
            return "pad_sustained"
        if polyphony_avg >= 2.0:
            return "block_comping"
        return "arpeggiated_comping"
    return "lead_melody"


def _bars_in_section(sec: SectionInfo, measures: list[MeasureInfo]) -> int:
    in_sec = [m for m in measures if sec.start_measure <= m.number <= sec.end_measure and not m.is_pickup]
    if in_sec:
        return len(in_sec)
    return max(1, sec.end_measure - sec.start_measure + 1)


def _finalize_section_arrangements(
    raw_sections: list[tuple[SectionInfo, list[InstrumentLayerSummary], float]],
    total_layer_count: int,
) -> tuple[list[SectionArrangement], list[float]]:
    """Compute entries/dropouts, normalized density scores, and texture labels across sections."""
    if not raw_sections:
        return [], []

    max_intensity = max((inten for _, _, inten in raw_sections), default=1.0)
    max_intensity = max(max_intensity, 1e-6)
    denom_layers = max(1, total_layer_count)

    prelim: list[tuple[SectionInfo, list[InstrumentLayerSummary], list[str], float]] = []
    for sec, layers, intensity in raw_sections:
        active_roles = [ly.role for ly in layers if ly.active]
        layer_frac = len(active_roles) / denom_layers
        inten_frac = float(np.clip(intensity / max_intensity, 0.0, 1.0))
        density = round(float(np.clip(0.55 * layer_frac + 0.45 * inten_frac, 0.0, 1.0)), 3)
        prelim.append((sec, layers, active_roles, density))

    densities = [d for *_, d in prelim]
    max_d = max(densities)
    min_d = min(densities)
    has_contrast = (max_d - min_d) >= 0.18
    peak_idx = int(np.argmax(densities)) if has_contrast and max_d >= 0.72 else -1

    results: list[SectionArrangement] = []
    prev_active: set[str] = set()
    prev_density = densities[0]

    for idx, (sec, layers, active_roles, density) in enumerate(prelim):
        cur_set = set(active_roles)
        entered = [r for r in active_roles if idx > 0 and r not in prev_active]
        exited = sorted(prev_active - cur_set) if idx > 0 else []

        texture: Literal["sparse", "medium", "dense", "breakdown", "climax"]
        if idx > 0 and (len(exited) >= 2 or (prev_density - density) >= 0.30):
            texture = "breakdown"
        elif idx == peak_idx:
            texture = "climax"
        elif density < 0.38:
            texture = "sparse"
        elif density <= 0.70:
            texture = "medium"
        else:
            texture = "dense"

        results.append(
            SectionArrangement(
                section_id=sec.id,
                section_label=sec.label,
                measure_range=(sec.start_measure, sec.end_measure),
                time_range=(sec.start_sec, sec.end_sec),
                active_layers=active_roles,
                entered_layers=entered,
                exited_layers=exited,
                density_score=density,
                texture=texture,
                layers=layers,
            )
        )
        prev_active = cur_set
        prev_density = density

    return results, [s.density_score for s in results]


# ---------------------------------------------------------------------------
# Audio-stem arrangement extractor (Demucs 4/6-stem or HPSS fallback)
# ---------------------------------------------------------------------------


def extract_arrangement_from_stems(
    stems: StemBundle,
    sections: list[SectionInfo],
    measures: list[MeasureInfo],
    *,
    sr: int = 22050,
    has_vocals: bool | None = None,
) -> ArrangementAnalysis:
    """Measure per-section activity, loudness, onset density, and register for every separated stem."""
    stem_map: dict[str, Path] = dict(stems.stem_paths)
    if not stem_map:
        stem_map = {
            "vocals": stems.vocals_path,
            "harmony": stems.harmony_path,
            "bass": stems.bass_path,
            "drums": stems.drums_path,
        }

    vocals_allowed = stems.has_vocals if has_vocals is None else has_vocals
    hop = 512

    # Load each stem once and cache frame-level RMS, onsets, and centroid
    stem_signals: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray, float, float]] = {}
    overall_layers: list[InstrumentLayerSummary] = []

    total_bars = max(1, len([m for m in measures if not m.is_pickup]) or len(measures))

    for role, path in stem_map.items():
        if role == "vocals" and not vocals_allowed:
            continue
        if not path.exists():
            continue
        y, _ = librosa.load(str(path), sr=sr, mono=True)
        if y.size < 1024:
            continue
        rms = librosa.feature.rms(y=y, frame_length=2048, hop_length=hop)[0]
        peak_rms = float(np.max(rms)) if rms.size else 0.0
        peak_db = _rms_to_db(peak_rms)
        if peak_rms < _SILENCE_RMS:
            continue

        onset_env = librosa.onset.onset_strength(y=y, sr=sr, hop_length=hop)
        centroid = librosa.feature.spectral_centroid(y=y, sr=sr, n_fft=2048, hop_length=hop)[0]
        stem_signals[role] = (rms, onset_env, centroid, peak_rms, peak_db)

        thresh = max(_SILENCE_RMS, 0.14 * peak_rms)
        active_mask = rms > thresh
        act_ratio = round(float(np.mean(active_mask)), 3)
        mean_rms = float(np.sqrt(np.mean(rms**2)))
        onsets_all = librosa.onset.onset_detect(
            onset_envelope=onset_env, sr=sr, hop_length=hop, backtrack=False
        )
        onset_per_bar = round(len(onsets_all) / total_bars, 2)
        cent_hz = (
            round(float(np.median(centroid[active_mask])), 1)
            if np.any(active_mask)
            else None
        )
        is_overall_active = (
            (act_ratio >= 0.03 and onset_per_bar >= 0.5)
            if role == "drums"
            else (act_ratio >= 0.12)
        )
        overall_layers.append(
            InstrumentLayerSummary(
                role=role,
                instrument=role,
                source="audio_stem",
                active=is_overall_active,
                activity_ratio=act_ratio,
                energy_db=_rms_to_db(mean_rms),
                onset_density_per_bar=onset_per_bar,
                spectral_centroid_hz=cent_hz,
                pattern_role=_classify_stem_pattern(role, onset_per_bar, act_ratio),
            )
        )

    if not stem_signals:
        return ArrangementAnalysis(source="none")

    effective_sections = sections
    if not effective_sections and measures:
        effective_sections = [
            SectionInfo(
                id="sec_1",
                label="Full Track",
                start_measure=measures[0].number,
                end_measure=measures[-1].number,
                start_sec=measures[0].start_sec,
                end_sec=measures[-1].end_sec,
            )
        ]

    raw_sections: list[tuple[SectionInfo, list[InstrumentLayerSummary], float]] = []
    for sec in effective_sections:
        n_bars = _bars_in_section(sec, measures)
        f0 = int(librosa.time_to_frames(sec.start_sec, sr=sr, hop_length=hop))
        f1 = int(librosa.time_to_frames(sec.end_sec, sr=sr, hop_length=hop))
        sec_layers: list[InstrumentLayerSummary] = []
        intensity_sum = 0.0

        for role, (rms, onset_env, centroid, peak_rms, peak_db) in stem_signals.items():
            s0 = max(0, min(f0, len(rms) - 1))
            s1 = max(s0 + 1, min(f1, len(rms)))
            seg_rms = rms[s0:s1]
            seg_onset = onset_env[s0:min(s1, len(onset_env))]
            seg_cent = centroid[s0:min(s1, len(centroid))]

            mean_rms = float(np.sqrt(np.mean(seg_rms**2))) if seg_rms.size else 0.0
            seg_peak_rms = float(np.max(seg_rms)) if seg_rms.size else 0.0
            energy_db = _rms_to_db(mean_rms)
            thresh = max(_SILENCE_RMS, 0.14 * peak_rms)
            active_mask = seg_rms > thresh
            act_ratio = round(float(np.mean(active_mask)), 3) if seg_rms.size else 0.0

            if seg_onset.size >= 4 and float(np.max(seg_onset)) > 0.25:
                onsets = librosa.onset.onset_detect(
                    onset_envelope=seg_onset, sr=sr, hop_length=hop, backtrack=False
                )
                onset_per_bar = round(len(onsets) / n_bars, 2)
            else:
                onset_per_bar = 0.0

            if role == "drums":
                # Percussive hits have short transients (low RMS duty cycle); judge on peak + onsets
                is_active = (
                    seg_peak_rms > max(_SILENCE_RMS * 2.0, 0.20 * peak_rms)
                    and (onset_per_bar >= 1.0 or act_ratio >= 0.08)
                )
            else:
                is_active = (
                    act_ratio >= 0.18
                    and energy_db > _SILENCE_DB
                    and energy_db >= (peak_db - 22.0)
                )
            cent_hz = (
                round(float(np.median(seg_cent[active_mask[: len(seg_cent)]])), 1)
                if seg_cent.size and np.any(active_mask[: len(seg_cent)])
                else None
            )
            if is_active:
                intensity_sum += (mean_rms / max(peak_rms, 1e-6)) + 0.15 * min(onset_per_bar, 8.0) / 8.0

            sec_layers.append(
                InstrumentLayerSummary(
                    role=role,
                    instrument=role,
                    source="audio_stem",
                    active=is_active,
                    activity_ratio=act_ratio,
                    energy_db=energy_db,
                    onset_density_per_bar=onset_per_bar,
                    spectral_centroid_hz=cent_hz,
                    pattern_role=_classify_stem_pattern(role, onset_per_bar, act_ratio) if is_active else "silent",
                )
            )
        raw_sections.append((sec, sec_layers, intensity_sum))

    sec_arrs, energy_arc = _finalize_section_arrangements(raw_sections, len(stem_signals))
    detected_roles = [ly.role for ly in overall_layers if ly.active] or list(stem_signals.keys())

    return ArrangementAnalysis(
        source="audio_stems",
        detected_roles=detected_roles,
        layers_overall=overall_layers,
        sections=sec_arrs,
        energy_arc=energy_arc,
    )


# ---------------------------------------------------------------------------
# Symbolic multi-instrument arrangement extractor (MusicXML / MIDI / MuScriptor)
# ---------------------------------------------------------------------------


def _symbolic_layer_stats(
    track: TrackNotes,
    notes: list,
    n_bars: int,
) -> InstrumentLayerSummary:
    if not notes:
        return InstrumentLayerSummary(
            role=track.role,
            instrument=track.instrument,
            source="symbolic",
            active=False,
            activity_ratio=0.0,
            note_density_per_bar=0.0,
            polyphony_avg=0.0,
            pattern_role="silent",
        )

    active_bars = len({n.measure for n in notes})
    act_ratio = round(float(np.clip(active_bars / max(1, n_bars), 0.0, 1.0)), 3)
    notes_per_bar = round(len(notes) / max(1, n_bars), 2)

    by_onset: dict[float, int] = defaultdict(int)
    for n in notes:
        by_onset[round(n.start_sec, 2)] += 1
    onsets_per_bar = round(len(by_onset) / max(1, n_bars), 2)
    poly_avg = round(float(np.mean(list(by_onset.values()))), 2) if by_onset else 1.0

    reg_low: str | None = None
    reg_high: str | None = None
    if track.role != "drums":
        midis = [n.midi for n in notes]
        reg_low = midi_to_pitch_name(min(midis))
        reg_high = midi_to_pitch_name(max(midis))

    is_active = act_ratio >= 0.15 and len(notes) >= 1
    return InstrumentLayerSummary(
        role=track.role,
        instrument=track.instrument,
        source="symbolic",
        active=is_active,
        activity_ratio=act_ratio,
        note_density_per_bar=notes_per_bar,
        onset_density_per_bar=onsets_per_bar,
        polyphony_avg=poly_avg,
        register_low=reg_low,
        register_high=reg_high,
        pattern_role=_classify_symbolic_pattern(track.role, notes_per_bar, onsets_per_bar, poly_avg)
        if is_active
        else "silent",
    )


def extract_arrangement_from_tracks(
    tracks: list[TrackNotes],
    sections: list[SectionInfo],
    measures: list[MeasureInfo],
) -> ArrangementAnalysis:
    """Measure per-section instrument activity, density, polyphony, and register from symbolic tracks."""
    non_empty = [t for t in tracks if t.notes]
    if not non_empty:
        return ArrangementAnalysis(source="none")

    total_bars = max(1, len([m for m in measures if not m.is_pickup]) or len(measures))
    overall_layers = [_symbolic_layer_stats(tr, tr.notes, total_bars) for tr in non_empty]

    effective_sections = sections
    if not effective_sections and measures:
        effective_sections = [
            SectionInfo(
                id="sec_1",
                label="Full Score",
                start_measure=measures[0].number,
                end_measure=measures[-1].number,
                start_sec=measures[0].start_sec,
                end_sec=measures[-1].end_sec,
            )
        ]

    raw_sections: list[tuple[SectionInfo, list[InstrumentLayerSummary], float]] = []
    for sec in effective_sections:
        n_bars = _bars_in_section(sec, measures)
        sec_layers: list[InstrumentLayerSummary] = []
        intensity_sum = 0.0
        for tr in non_empty:
            sec_notes = [n for n in tr.notes if sec.start_measure <= n.measure <= sec.end_measure]
            summary = _symbolic_layer_stats(tr, sec_notes, n_bars)
            if summary.active:
                nd = summary.note_density_per_bar or 0.0
                intensity_sum += 1.0 + 0.35 * min(nd, 16.0) / 16.0
            sec_layers.append(summary)
        raw_sections.append((sec, sec_layers, intensity_sum))

    sec_arrs, energy_arc = _finalize_section_arrangements(raw_sections, len(non_empty))
    detected_roles = [ly.role for ly in overall_layers if ly.active]

    return ArrangementAnalysis(
        source="symbolic_tracks",
        detected_roles=detected_roles,
        layers_overall=overall_layers,
        sections=sec_arrs,
        energy_arc=energy_arc,
    )


def merge_hybrid_arrangement(
    symbolic_arr: ArrangementAnalysis,
    stem_arr: ArrangementAnalysis,
) -> ArrangementAnalysis:
    """Enrich symbolic arrangement summaries with audio loudness & centroid from paired stems."""
    if symbolic_arr.source == "none":
        return stem_arr
    if stem_arr.source == "none":
        return symbolic_arr

    role_map = {"vocal": "vocals", "piano": "piano", "guitar": "guitar", "bass": "bass", "drums": "drums"}

    def match_stem(sym_role: str, stem_layers: list[InstrumentLayerSummary]) -> InstrumentLayerSummary | None:
        by_role = {ly.role: ly for ly in stem_layers}
        target = role_map.get(sym_role, sym_role)
        if target in by_role:
            return by_role[target]
        if sym_role in {"piano", "guitar", "harmony"}:
            return by_role.get("harmony") or by_role.get("other")
        return None

    merged_overall: list[InstrumentLayerSummary] = []
    for ly in symbolic_arr.layers_overall:
        st = match_stem(ly.role, stem_arr.layers_overall)
        merged_overall.append(
            ly.model_copy(
                update={
                    "source": "hybrid",
                    "energy_db": st.energy_db if st else ly.energy_db,
                    "spectral_centroid_hz": st.spectral_centroid_hz if st else ly.spectral_centroid_hz,
                }
            )
        )

    stem_by_sec = {s.section_id: s for s in stem_arr.sections}
    merged_sections: list[SectionArrangement] = []
    for sec in symbolic_arr.sections:
        st_sec = stem_by_sec.get(sec.section_id)
        if st_sec is None:
            merged_sections.append(sec)
            continue
        new_layers = []
        for ly in sec.layers:
            st = match_stem(ly.role, st_sec.layers)
            new_layers.append(
                ly.model_copy(
                    update={
                        "source": "hybrid",
                        "energy_db": st.energy_db if st else ly.energy_db,
                        "spectral_centroid_hz": st.spectral_centroid_hz if st else ly.spectral_centroid_hz,
                    }
                )
            )
        merged_sections.append(sec.model_copy(update={"layers": new_layers}))

    return ArrangementAnalysis(
        source="hybrid",
        detected_roles=symbolic_arr.detected_roles,
        layers_overall=merged_overall,
        sections=merged_sections,
        energy_arc=symbolic_arr.energy_arc,
    )
