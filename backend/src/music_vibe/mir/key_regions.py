"""Local key-region (modulation) estimation over the measure grid.

Approach: windowed Krumhansl-Schmuckler correlations per measure feed an HMM over the 24
major/minor keys. Switching key is expensive (so a modulation needs several bars of sustained
evidence), switching between relative major/minor is even more expensive (they share a pitch
collection, so chroma alone can't tell them apart), and each region's major/minor choice is
then settled with chord-level cadence evidence inside the region.
"""

from __future__ import annotations

import librosa
import numpy as np

from music_vibe.theory.ir import ChordEvent, KeyInfo, KeyRegion, MeasureInfo
from music_vibe.theory.music_utils import PC_FLATS, PC_SHARPS, TONIC_TO_PC

KEY_SWITCH_PENALTY = 0.9
RELATIVE_SWITCH_PENALTY = 1.6
GLOBAL_KEY_PRIOR = 0.02
WINDOW_BARS = 4
MIN_REGION_BARS = 4


def _key_states() -> list[tuple[int, str]]:
    return [(pc, mode) for mode in ("major", "minor") for pc in range(12)]


def _is_relative(a: tuple[int, str], b: tuple[int, str]) -> bool:
    ma, mb = a[1], b[1]
    if ma == mb:
        return False
    major, minor = (a, b) if ma == "major" else (b, a)
    return (major[0] - minor[0]) % 12 == 3


def _spell(pc: int, prefer_flats: bool) -> str:
    use_flats = prefer_flats or pc in {1, 3, 5, 8, 10}
    return (PC_FLATS if use_flats else PC_SHARPS)[pc % 12]


def estimate_key_regions_from_measure_chroma(
    measures: list[MeasureInfo],
    dists: np.ndarray,
    *,
    global_key: KeyInfo,
    chords: list[ChordEvent],
    prefer_flats: bool = False,
) -> list[KeyRegion]:
    """Return contiguous key regions covering every measure from per-measure 12-d PC distributions."""
    from music_vibe.mir.chords import KS_MAJOR, KS_MINOR, _refine_key_with_cadences

    if not measures:
        return []

    def whole_song_region() -> list[KeyRegion]:
        return [
            KeyRegion(
                start_measure=measures[0].number,
                end_measure=measures[-1].number,
                start_sec=measures[0].start_sec,
                end_sec=measures[-1].end_sec,
                tonic=global_key.tonic,
                mode=global_key.mode,
                confidence=global_key.confidence,
            )
        ]

    n_bars = len(measures)
    if n_bars < 2 * MIN_REGION_BARS:
        return whole_song_region()

    states = _key_states()
    profiles = [np.roll(KS_MAJOR if mode == "major" else KS_MINOR, pc) for pc, mode in states]
    global_state = (TONIC_TO_PC.get(global_key.tonic, 0), global_key.mode)

    # Windowed correlation emissions
    half = WINDOW_BARS // 2
    emis = np.zeros((n_bars, len(states)))
    for i in range(n_bars):
        lo, hi = max(0, i - half), min(n_bars, i + half)
        window = np.sum(dists[lo:hi], axis=0)
        if float(np.sum(window)) < 1e-8:
            continue
        for s, prof in enumerate(profiles):
            c = float(np.corrcoef(window, prof)[0, 1])
            emis[i, s] = 0.0 if np.isnan(c) else c
            if states[s] == global_state:
                emis[i, s] += GLOBAL_KEY_PRIOR

    # Viterbi with switch penalties
    n_s = len(states)
    trans = np.zeros((n_s, n_s))
    for a in range(n_s):
        for b in range(n_s):
            if a == b:
                continue
            trans[a, b] = RELATIVE_SWITCH_PENALTY if _is_relative(states[a], states[b]) else KEY_SWITCH_PENALTY
    dp = np.zeros((n_bars, n_s))
    back = np.zeros((n_bars, n_s), dtype=np.int32)
    dp[0] = emis[0]
    for t in range(1, n_bars):
        cand = dp[t - 1][:, None] - trans  # (from, to)
        back[t] = np.argmax(cand, axis=0)
        dp[t] = cand[back[t], np.arange(n_s)] + emis[t]
    path = [0] * n_bars
    path[-1] = int(np.argmax(dp[-1]))
    for t in range(n_bars - 2, -1, -1):
        path[t] = int(back[t + 1, path[t + 1]])

    # Collapse to runs and absorb runs shorter than MIN_REGION_BARS into their longer neighbour
    runs: list[list[int]] = []  # [state, start_idx, end_idx]
    for i, s in enumerate(path):
        if runs and runs[-1][0] == s:
            runs[-1][2] = i
        else:
            runs.append([s, i, i])
    changed = True
    while changed and len(runs) > 1:
        changed = False
        for r_i, (s, a, b) in enumerate(runs):
            if b - a + 1 >= MIN_REGION_BARS:
                continue
            left = runs[r_i - 1] if r_i > 0 else None
            right = runs[r_i + 1] if r_i + 1 < len(runs) else None
            target = max(
                (x for x in (left, right) if x is not None), key=lambda x: x[2] - x[1]
            )
            target[1], target[2] = min(target[1], a), max(target[2], b)
            runs.pop(r_i)
            changed = True
            break
        # Merge neighbours that ended up with the same key
        merged: list[list[int]] = []
        for r in runs:
            if merged and merged[-1][0] == r[0]:
                merged[-1][2] = r[2]
            else:
                merged.append(r)
        runs = merged

    regions: list[KeyRegion] = []
    for s, a, b in runs:
        pc, mode = states[s]
        m_lo, m_hi = measures[a].number, measures[b].number
        region_chords = [c for c in chords if m_lo <= c.measure <= m_hi]
        # Settle major vs. relative minor inside the region with cadence evidence
        rel = ((pc + 9) % 12, "minor") if mode == "major" else ((pc + 3) % 12, "major")
        pc_dist = np.sum(dists[a : b + 1], axis=0)
        guess = KeyInfo(tonic=_spell(pc, prefer_flats), mode=mode)
        refined = _refine_key_with_cadences(
            guess, region_chords, pc_dist, prefer_flats=prefer_flats, allowed={(pc, mode), rel}
        )
        r_pc = TONIC_TO_PC.get(refined.tonic, pc)
        # Same pitch collection as the global key -> keep the global (whole-song cadence-aware) label
        if (r_pc, refined.mode) == global_state or _is_relative((r_pc, refined.mode), global_state):
            tonic, r_mode = global_key.tonic, global_key.mode
        else:
            tonic, r_mode = refined.tonic, refined.mode
        # Confidence: mean emission margin of the region key over the best other key
        s_idx = states.index((TONIC_TO_PC.get(tonic, pc), r_mode))
        margins = []
        for i in range(a, b + 1):
            others = np.delete(emis[i], s_idx)
            margins.append(float(emis[i, s_idx]) - float(np.max(others)))
        conf = float(np.clip(0.5 + np.mean(margins) / 0.2, 0.0, 1.0))
        regions.append(
            KeyRegion(
                start_measure=m_lo,
                end_measure=m_hi,
                start_sec=measures[a].start_sec,
                end_sec=measures[b].end_sec,
                tonic=tonic,
                mode=r_mode,
                confidence=round(conf, 3),
            )
        )

    # Merge adjacent regions that resolved to the same label
    out: list[KeyRegion] = []
    for r in regions:
        if out and out[-1].label == r.label:
            out[-1].end_measure = r.end_measure
            out[-1].end_sec = r.end_sec
            if out[-1].confidence is not None and r.confidence is not None:
                out[-1].confidence = round((out[-1].confidence + r.confidence) / 2, 3)
        else:
            out.append(r)
    if len(out) == 1:
        # No modulation: the single region is the (cadence-refined) global key by definition
        return whole_song_region()
    return out


def estimate_key_regions(
    measures: list[MeasureInfo],
    chroma_harm: np.ndarray,
    chroma_bass: np.ndarray,
    *,
    sr: int,
    hop_length: int,
    global_key: KeyInfo,
    chords: list[ChordEvent],
    prefer_flats: bool = False,
) -> list[KeyRegion]:
    """Return contiguous key regions covering every measure (one region when no modulation)."""
    if not measures:
        return []
    n_bars = len(measures)
    dists = np.zeros((n_bars, 12))
    for i, m in enumerate(measures):
        f0 = int(librosa.time_to_frames(m.start_sec, sr=sr, hop_length=hop_length))
        f1 = max(f0 + 1, int(librosa.time_to_frames(m.end_sec, sr=sr, hop_length=hop_length)))
        f0 = min(f0, chroma_harm.shape[1] - 1)
        f1 = min(f1, chroma_harm.shape[1])
        h = np.mean(chroma_harm[:, f0:f1], axis=1) if f1 > f0 else np.zeros(12)
        b = np.mean(chroma_bass[:, f0:f1], axis=1) if f1 > f0 and f0 < chroma_bass.shape[1] else np.zeros(12)
        hn = h / max(float(np.linalg.norm(h)), 1e-8)
        bn = b / max(float(np.linalg.norm(b)), 1e-8)
        dists[i] = 0.68 * hn + 0.32 * bn
    return estimate_key_regions_from_measure_chroma(
        measures,
        dists,
        global_key=global_key,
        chords=chords,
        prefer_flats=prefer_flats,
    )
