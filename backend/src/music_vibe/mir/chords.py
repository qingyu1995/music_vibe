"""Genre-adaptive Pop & Jazz chord recognition and Krumhansl-Schmuckler key detection."""

from __future__ import annotations

from dataclasses import dataclass

import librosa
import numpy as np

from music_vibe.mir.audio_prep import PreparedAudio
from music_vibe.mir.stems import StemBundle
from music_vibe.profiles.base import GenreProfile
from music_vibe.theory.ir import ChordEvent, KeyInfo, MeasureInfo
from music_vibe.theory.music_utils import PC_FLATS, PC_SHARPS

# Keys conventionally spelled with flats
FLAT_KEY_TONICS = {"F", "Bb", "Eb", "Ab", "Db", "Gb", "D minor", "G minor", "C minor", "F minor", "Bb minor"}

# Krumhansl-Schmuckler key profiles (C major & C minor)
KS_MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88], dtype=np.float64)
KS_MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17], dtype=np.float64)


@dataclass(frozen=True)
class ChordQualitySpec:
    quality: str
    suffix: str
    intervals: tuple[int, ...]
    required_color: tuple[int, ...] = ()  # Color tones that must have noticeable energy


POP_QUALITIES: tuple[ChordQualitySpec, ...] = (
    ChordQualitySpec("maj", "", (0, 4, 7)),
    ChordQualitySpec("min", "m", (0, 3, 7)),
    ChordQualitySpec("maj7", "maj7", (0, 4, 7, 11), (11,)),
    ChordQualitySpec("min7", "m7", (0, 3, 7, 10), (10,)),
    ChordQualitySpec("dom7", "7", (0, 4, 7, 10), (10,)),
    ChordQualitySpec("maj_add9", "add9", (0, 2, 4, 7), (2,)),
    ChordQualitySpec("sus4", "sus4", (0, 5, 7), (5,)),
    ChordQualitySpec("sus2", "sus2", (0, 2, 7), (2,)),
    ChordQualitySpec("dim", "dim", (0, 3, 6), (6,)),
)

JAZZ_QUALITIES: tuple[ChordQualitySpec, ...] = (
    ChordQualitySpec("maj7", "maj7", (0, 4, 7, 11), (11,)),
    ChordQualitySpec("maj9", "maj9", (0, 2, 4, 7, 11), (2, 11)),
    ChordQualitySpec("min7", "m7", (0, 3, 7, 10), (10,)),
    ChordQualitySpec("min9", "m9", (0, 2, 3, 7, 10), (2, 10)),
    ChordQualitySpec("dom7", "7", (0, 4, 7, 10), (10,)),
    ChordQualitySpec("dom13", "13", (0, 4, 7, 9, 10), (9, 10)),
    ChordQualitySpec("dom7#11", "7#11", (0, 4, 6, 7, 10), (6, 10)),
    ChordQualitySpec("dom7alt", "7alt", (0, 1, 3, 4, 8, 10), (1, 8, 10)),
    ChordQualitySpec("m7b5", "m7b5", (0, 3, 6, 10), (6, 10)),
    ChordQualitySpec("dim7", "dim7", (0, 3, 6, 9), (6, 9)),
    ChordQualitySpec("maj", "", (0, 4, 7)),
    ChordQualitySpec("min", "m", (0, 3, 7)),
)


def _spell_pc(pc: int, use_flats: bool) -> str:
    return (PC_FLATS if use_flats else PC_SHARPS)[pc % 12]


def _build_template(root_pc: int, spec: ChordQualitySpec) -> np.ndarray:
    vec = np.zeros(12, dtype=np.float64)
    for idx, interval in enumerate(spec.intervals):
        weight = 1.25 if idx == 0 else (1.05 if interval in {3, 4, 7} else 0.9)
        vec[(root_pc + interval) % 12] = weight
    norm = float(np.linalg.norm(vec))
    return vec / max(norm, 1e-8)


def estimate_global_key_from_chroma(
    chroma: np.ndarray,
    *,
    bass_chroma: np.ndarray | None = None,
    prefer_flats: bool = False,
) -> KeyInfo:
    """Estimate global key and mode via bass-aware Krumhansl-Schmuckler correlation."""
    if chroma.size == 0 or float(np.sum(chroma)) < 1e-6:
        return KeyInfo(tonic="Bb" if prefer_flats else "C", mode="major")

    harm_dist = np.mean(chroma, axis=1)
    harm_dist = harm_dist / max(float(np.linalg.norm(harm_dist)), 1e-8)
    if bass_chroma is not None and bass_chroma.size > 0 and float(np.sum(bass_chroma)) > 1e-6:
        bass_dist = np.mean(bass_chroma, axis=1)
        bass_dist = bass_dist / max(float(np.linalg.norm(bass_dist)), 1e-8)
        pc_dist = 0.68 * harm_dist + 0.32 * bass_dist
    else:
        pc_dist = harm_dist

    best_score = -1e9
    best_pc = 0
    best_mode = "major"

    for root in range(12):
        maj_prof = np.roll(KS_MAJOR, root)
        min_prof = np.roll(KS_MINOR, root)
        maj_corr = float(np.corrcoef(pc_dist, maj_prof)[0, 1])
        min_corr = float(np.corrcoef(pc_dist, min_prof)[0, 1])
        if not np.isnan(maj_corr) and maj_corr > best_score:
            best_score, best_pc, best_mode = maj_corr, root, "major"
        if not np.isnan(min_corr) and min_corr > best_score:
            best_score, best_pc, best_mode = min_corr, root, "minor"

    use_flats = prefer_flats or best_pc in {1, 3, 5, 8, 10}
    tonic = _spell_pc(best_pc, use_flats)
    return KeyInfo(tonic=tonic, mode=best_mode)


def _refine_key_with_cadences(
    key_info: KeyInfo,
    chords: list[ChordEvent],
    pc_dist: np.ndarray,
    *,
    prefer_flats: bool,
) -> KeyInfo:
    """Break close KS key ties using cadential resolutions (V->I, ii-V-I, and V7/V13 anchors)."""
    if len(chords) < 3:
        return key_info

    from music_vibe.theory.music_utils import TONIC_TO_PC

    dom_or_maj = {"maj", "dom7", "dom13", "dom7#11", "dom7alt", "maj_add9"}
    strict_dom = {"dom7", "dom13", "dom7#11", "dom7alt"}
    maj_tonic = {"maj", "maj7", "maj9", "maj_add9"}
    min_tonic = {"min", "min7", "min9"}

    candidates: list[tuple[float, int, str]] = []
    chord_pcs = [TONIC_TO_PC.get(c.root, -1) for c in chords]
    for root in range(12):
        for mode, prof in (("major", KS_MAJOR), ("minor", KS_MINOR)):
            corr = float(np.corrcoef(pc_dist, np.roll(prof, root))[0, 1])
            if np.isnan(corr):
                continue
            cadence_bonus = 0.0
            for idx, c in enumerate(chords):
                # Dominant 7th/13th chord on scale degree 5 strongly anchors the tonic key
                if (chord_pcs[idx] - root) % 12 == 7 and c.quality in strict_dom:
                    cadence_bonus += 0.08 if mode == "major" else 0.04

                if chord_pcs[idx] != root:
                    continue
                is_tonic_qual = (c.quality in maj_tonic) if mode == "major" else (c.quality in min_tonic)
                if not is_tonic_qual:
                    continue

                cadence_bonus += 0.025
                # Authentic V -> I requires a MAJOR or DOMINANT V chord (never minor v)
                if (
                    idx > 0
                    and (chord_pcs[idx - 1] - root) % 12 == 7
                    and chords[idx - 1].quality in dom_or_maj
                ):
                    cadence_bonus += 0.11
                    # Full ii -> V -> I turnaround
                    if (
                        idx > 1
                        and (chord_pcs[idx - 2] - root) % 12 == 2
                        and chords[idx - 2].quality in min_tonic
                    ):
                        cadence_bonus += 0.09
                # Neo-Soul / Pop stepwise descent landing on I (iii -> ii -> I)
                if idx > 1 and (chord_pcs[idx - 2] - root) % 12 == 4 and (chord_pcs[idx - 1] - root) % 12 == 2:
                    cadence_bonus += 0.12

            candidates.append((corr + min(cadence_bonus, 0.38), root, mode))

    if not candidates:
        return key_info
    candidates.sort(key=lambda item: item[0], reverse=True)
    _, best_pc, best_mode = candidates[0]
    use_flats = prefer_flats or best_pc in {1, 3, 5, 8, 10}
    return KeyInfo(tonic=_spell_pc(best_pc, use_flats), mode=best_mode)


def _score_candidate(
    bar_chroma: np.ndarray,
    bass_chroma: np.ndarray,
    root_pc: int,
    spec: ChordQualitySpec,
    template: np.ndarray,
) -> float:
    norm_c = bar_chroma / max(float(np.linalg.norm(bar_chroma)), 1e-8)
    sim = float(np.dot(norm_c, template))

    # Color-tone presence check prevents extended chords from matching plain triads and vice versa
    max_val = float(np.max(bar_chroma)) + 1e-8
    rel_chroma = bar_chroma / max_val
    color_bonus = 0.0
    for interval in spec.required_color:
        tone_e = float(rel_chroma[(root_pc + interval) % 12])
        if tone_e >= 0.22:
            color_bonus += 0.065
        else:
            color_bonus -= 0.14

    # Penalize unmodeled strong non-chord tones so rich chords beat plain triads when 7th/9th/#11 are actually played
    chord_pcs = {(root_pc + iv) % 12 for iv in spec.intervals}
    outside_energy = sum(float(rel_chroma[p]) for p in range(12) if p not in chord_pcs and rel_chroma[p] > 0.30)
    outside_penalty = 0.045 * outside_energy

    # Strong bass root confirmation disambiguates extended chords (e.g., Cm7 vs Eb, Abmaj9 vs Cm7)
    bass_max = float(np.max(bass_chroma)) + 1e-8
    bass_rel = bass_chroma / bass_max
    bass_bonus = 0.26 * float(bass_rel[root_pc]) if bass_max > 1e-4 else 0.0

    return sim + color_bonus + bass_bonus - outside_penalty


def recognize_chords_and_key(
    prepared: PreparedAudio,
    stems: StemBundle,
    measures: list[MeasureInfo],
    profile: GenreProfile,
) -> tuple[KeyInfo, list[ChordEvent]]:
    """Recognize beat/bar-aligned Pop or Jazz chords + global key using CQT chroma + Viterbi smoothing."""
    sr = prepared.sample_rate
    y_harm, _ = librosa.load(str(stems.harmony_path), sr=sr, mono=True)
    y_bass, _ = librosa.load(str(stems.bass_path), sr=sr, mono=True)

    hop = 512
    if y_harm.size < 2048 or float(np.max(np.abs(y_harm))) < 1e-5:
        key_info = KeyInfo(tonic="Bb" if profile.id == "jazz" else "C", mode="major")
        return key_info, []

    chroma_harm = librosa.feature.chroma_cqt(y=y_harm, sr=sr, hop_length=hop, bins_per_octave=36)
    chroma_bass = librosa.feature.chroma_cqt(
        y=y_bass,
        sr=sr,
        hop_length=hop,
        fmin=float(librosa.note_to_hz("C1")),
        n_octaves=3,
    )

    prefer_flats = profile.id in {"jazz", "rnb_neosoul"}
    key_info = estimate_global_key_from_chroma(
        chroma_harm, bass_chroma=chroma_bass, prefer_flats=prefer_flats
    )
    use_flats = key_info.tonic in FLAT_KEY_TONICS or key_info.label in FLAT_KEY_TONICS or prefer_flats

    qualities = JAZZ_QUALITIES if profile.chord_vocabulary == "jazz_full" else POP_QUALITIES
    candidates: list[tuple[int, ChordQualitySpec, np.ndarray]] = [
        (root_pc, spec, _build_template(root_pc, spec))
        for root_pc in range(12)
        for spec in qualities
    ]
    n_states = len(candidates)

    if not measures:
        return key_info, []

    # Build emission score matrix (n_measures x n_states)
    n_bars = len(measures)
    scores = np.zeros((n_bars, n_states), dtype=np.float64)
    bar_bass_peaks: list[int | None] = []

    for b_idx, m in enumerate(measures):
        f0 = int(librosa.time_to_frames(m.start_sec, sr=sr, hop_length=hop))
        f1 = max(f0 + 1, int(librosa.time_to_frames(m.end_sec, sr=sr, hop_length=hop)))
        f0 = min(f0, chroma_harm.shape[1] - 1)
        f1 = min(f1, chroma_harm.shape[1])

        b_harm = np.mean(chroma_harm[:, f0:f1], axis=1)
        b_bass = np.mean(chroma_bass[:, f0:f1], axis=1) if f0 < chroma_bass.shape[1] else np.zeros(12)
        bar_bass_peaks.append(int(np.argmax(b_bass)) if float(np.max(b_bass)) > 0.2 else None)

        for s_idx, (root_pc, spec, tmpl) in enumerate(candidates):
            scores[b_idx, s_idx] = _score_candidate(b_harm, b_bass, root_pc, spec, tmpl)

    # Lightweight Viterbi smoothing across measures (small stay bonus prevents single-frame flicker)
    stay_bonus = 0.025
    dp = np.zeros_like(scores)
    backptr = np.zeros((n_bars, n_states), dtype=np.int32)
    dp[0] = scores[0]
    for t in range(1, n_bars):
        prev_best = int(np.argmax(dp[t - 1]))
        prev_max = float(dp[t - 1, prev_best])
        for s in range(n_states):
            stay_val = float(dp[t - 1, s]) + stay_bonus
            if stay_val >= prev_max:
                dp[t, s] = stay_val + scores[t, s]
                backptr[t, s] = s
            else:
                dp[t, s] = prev_max + scores[t, s]
                backptr[t, s] = prev_best

    best_path = [0] * n_bars
    best_path[-1] = int(np.argmax(dp[-1]))
    for t in range(n_bars - 2, -1, -1):
        best_path[t] = int(backptr[t + 1, best_path[t + 1]])

    chords: list[ChordEvent] = []
    for b_idx, m in enumerate(measures):
        root_pc, spec, _ = candidates[best_path[b_idx]]
        root_name = _spell_pc(root_pc, use_flats)
        bass_pc = bar_bass_peaks[b_idx]
        chord_pcs_int = [(root_pc + iv) % 12 for iv in spec.intervals]
        pitch_classes = [_spell_pc(p, use_flats) for p in chord_pcs_int]

        # Only annotate slash bass when bass is a clear non-root chord tone (inversion)
        bass_name = root_name
        symbol = f"{root_name}{spec.suffix}"
        if bass_pc is not None and bass_pc != root_pc and bass_pc in chord_pcs_int[:3]:
            bass_name = _spell_pc(bass_pc, use_flats)
            symbol = f"{symbol}/{bass_name}"

        chords.append(
            ChordEvent(
                id=f"ch_{m.number:02d}",
                measure=m.number,
                beat=1.0,
                start_sec=m.start_sec,
                end_sec=m.end_sec,
                symbol=symbol,
                root=root_name,
                quality=spec.quality,
                bass=bass_name,
                pitch_classes=pitch_classes,
                key_context=key_info.label,
            )
        )

    harm_dist = np.mean(chroma_harm, axis=1)
    harm_dist = harm_dist / max(float(np.linalg.norm(harm_dist)), 1e-8)
    bass_dist = np.mean(chroma_bass, axis=1) if chroma_bass.size > 0 else np.zeros(12)
    bass_norm = float(np.linalg.norm(bass_dist))
    pc_dist = (0.68 * harm_dist + 0.32 * (bass_dist / bass_norm)) if bass_norm > 1e-8 else harm_dist
    key_info = _refine_key_with_cadences(key_info, chords, pc_dist, prefer_flats=prefer_flats)
    for ch in chords:
        ch.key_context = key_info.label

    return key_info, chords
