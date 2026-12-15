"""Genre-adaptive beat-level Pop & Jazz chord recognition, inversions, and key detection."""

from __future__ import annotations

from dataclasses import dataclass

import librosa
import numpy as np

from music_vibe.mir.audio_prep import PreparedAudio
from music_vibe.mir.stems import StemBundle
from music_vibe.profiles.base import GenreProfile
from music_vibe.theory.ir import ChordEvent, KeyInfo, KeyRegion, MeasureInfo, Timeline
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


def _cadence_bonus(chords: list[ChordEvent], root: int, mode: str) -> float:
    """Functional evidence that (root, mode) is the tonic: V(7)->I, ii-V-I, iii-ii-I, tonic chords."""
    from music_vibe.theory.music_utils import TONIC_TO_PC

    dom_or_maj = {"maj", "dom7", "dom13", "dom7#11", "dom7alt", "maj_add9"}
    strict_dom = {"dom7", "dom13", "dom7#11", "dom7alt"}
    maj_tonic = {"maj", "maj7", "maj9", "maj_add9"}
    min_tonic = {"min", "min7", "min9"}

    chord_pcs = [TONIC_TO_PC.get(c.root, -1) for c in chords]
    bonus = 0.0
    for idx, c in enumerate(chords):
        # Dominant 7th/13th chord on scale degree 5 strongly anchors the tonic key
        if (chord_pcs[idx] - root) % 12 == 7 and c.quality in strict_dom:
            bonus += 0.08 if mode == "major" else 0.04
        if chord_pcs[idx] != root:
            continue
        is_tonic_qual = (c.quality in maj_tonic) if mode == "major" else (c.quality in min_tonic)
        if not is_tonic_qual:
            continue
        bonus += 0.025
        # Authentic V -> I requires a MAJOR or DOMINANT V chord (never minor v)
        if idx > 0 and (chord_pcs[idx - 1] - root) % 12 == 7 and chords[idx - 1].quality in dom_or_maj:
            bonus += 0.11
            # Full ii -> V -> I turnaround
            if idx > 1 and (chord_pcs[idx - 2] - root) % 12 == 2 and chords[idx - 2].quality in min_tonic:
                bonus += 0.09
        # Neo-Soul / Pop stepwise descent landing on I (iii -> ii -> I)
        if idx > 1 and (chord_pcs[idx - 2] - root) % 12 == 4 and (chord_pcs[idx - 1] - root) % 12 == 2:
            bonus += 0.12
    return min(bonus, 0.38)


def _refine_key_with_cadences(
    key_info: KeyInfo,
    chords: list[ChordEvent],
    pc_dist: np.ndarray,
    *,
    prefer_flats: bool,
    allowed: set[tuple[int, str]] | None = None,
) -> KeyInfo:
    """Break close KS key ties using cadential resolutions (V->I, ii-V-I, and V7/V13 anchors).

    ``allowed`` restricts candidates (e.g. to a key and its relative major/minor). The returned
    confidence is the margin between the best and runner-up candidate scores.
    """
    if len(chords) < 3:
        return key_info

    candidates: list[tuple[float, int, str]] = []
    for root in range(12):
        for mode, prof in (("major", KS_MAJOR), ("minor", KS_MINOR)):
            if allowed is not None and (root, mode) not in allowed:
                continue
            corr = float(np.corrcoef(pc_dist, np.roll(prof, root))[0, 1])
            if np.isnan(corr):
                continue
            candidates.append((corr + _cadence_bonus(chords, root, mode), root, mode))

    if not candidates:
        return key_info
    candidates.sort(key=lambda item: item[0], reverse=True)
    best_score, best_pc, best_mode = candidates[0]
    runner_up = candidates[1][0] if len(candidates) > 1 else best_score - 0.3
    confidence = round(float(np.clip((best_score - runner_up) / 0.15, 0.0, 1.0)), 3)
    use_flats = prefer_flats or best_pc in {1, 3, 5, 8, 10}
    return KeyInfo(tonic=_spell_pc(best_pc, use_flats), mode=best_mode, confidence=confidence)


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
    # Judge colour tones against the chord's own 3rd/5th level, not the chroma maximum: in
    # bass-heavy mixes the root dominates and absolute thresholds hide every 7th.
    core = [float(rel_chroma[(root_pc + iv) % 12]) for iv in spec.intervals if iv in {3, 4, 7}]
    core_level = float(np.mean(core)) if core else 1.0
    color_thresh = float(np.clip(0.5 * core_level, 0.08, 0.22))
    color_bonus = 0.0
    for interval in spec.required_color:
        tone_e = float(rel_chroma[(root_pc + interval) % 12])
        if tone_e >= color_thresh:
            color_bonus += 0.065
        else:
            color_bonus -= 0.14

    # Penalize unmodeled strong non-chord tones so rich chords beat plain triads when 7th/9th/#11 are actually played
    chord_pcs = {(root_pc + iv) % 12 for iv in spec.intervals}
    outside_thresh = float(np.clip(0.6 * core_level, 0.10, 0.30))
    outside_energy = sum(
        float(rel_chroma[p]) for p in range(12) if p not in chord_pcs and rel_chroma[p] > outside_thresh
    )
    outside_penalty = 0.045 * outside_energy / max(core_level, 0.3)

    # Strong bass root confirmation disambiguates extended chords (e.g., Cm7 vs Eb, Abmaj9 vs Cm7)
    bass_max = float(np.max(bass_chroma)) + 1e-8
    bass_rel = bass_chroma / bass_max
    bass_bonus = 0.26 * float(bass_rel[root_pc]) if bass_max > 1e-4 else 0.0
    if bass_max > 1e-4:
        # Partial credit when the bass is the chord's 3rd or 5th (inversions such as A/C#),
        # so the upper-structure template, not just the bass note, decides the root.
        inv_pcs = [(root_pc + iv) % 12 for iv in spec.intervals if iv in {3, 4, 7}]
        inv_bass = max((float(bass_rel[p]) for p in inv_pcs), default=0.0)
        bass_bonus = max(bass_bonus, 0.20 * inv_bass)

    return sim + color_bonus + bass_bonus - outside_penalty


# Viterbi chord-change penalties by metrical position of the NEW chord's first beat.
# Changes are free on downbeats, cheap on the mid-bar strong beat, and expensive elsewhere,
# so we capture two-chords-per-bar harmonic rhythm without flickering on melody notes.
CHANGE_PENALTY_DOWNBEAT = 0.0
CHANGE_PENALTY_STRONG = 0.10
CHANGE_PENALTY_WEAK = 0.28


@dataclass
class _BeatSlot:
    measure: int
    beat_in_measure: int
    start_sec: float
    end_sec: float


def _beat_slots(timeline: Timeline | list[MeasureInfo]) -> tuple[list[_BeatSlot], int]:
    """Beat spans from a Timeline (or 4 equal beats per measure for a bare measure list)."""
    if isinstance(timeline, Timeline) and timeline.beats:
        beats = timeline.beats
        measures = {m.number: m for m in timeline.measures}
        slots: list[_BeatSlot] = []
        for i, b in enumerate(beats):
            if i + 1 < len(beats):
                end = beats[i + 1].time_sec
            else:
                m = measures.get(b.measure)
                end = m.end_sec if m else b.time_sec + 0.5
            slots.append(_BeatSlot(b.measure, b.beat_in_measure, b.time_sec, max(end, b.time_sec + 1e-3)))
        return slots, timeline.beats_per_bar
    measures = timeline.measures if isinstance(timeline, Timeline) else timeline
    slots = []
    for m in measures:
        step = (m.end_sec - m.start_sec) / 4.0
        for k in range(4):
            s = m.start_sec + k * step
            slots.append(_BeatSlot(m.number, k + 1, s, s + step))
    return slots, 4


def _change_penalty(beat_in_measure: int, beats_per_bar: int) -> float:
    if beat_in_measure == 1:
        return CHANGE_PENALTY_DOWNBEAT
    if beats_per_bar % 2 == 0 and beat_in_measure == beats_per_bar // 2 + 1:
        return CHANGE_PENALTY_STRONG
    return CHANGE_PENALTY_WEAK


def _inversion_for_bass(bass_pc: int | None, root_pc: int, intervals: tuple[int, ...]) -> int | None:
    """0 = root position, 1/2/3 = 3rd/5th/7th in the bass, None = non-chord-tone bass (pedal/slash)."""
    if bass_pc is None or bass_pc == root_pc:
        return 0
    iv = (bass_pc - root_pc) % 12
    if iv not in intervals:
        return None
    if iv in {3, 4}:
        return 1
    if iv in {6, 7, 8}:
        return 2
    if iv in {9, 10, 11}:
        return 3
    return None


def decode_chords_and_keys_from_beat_chroma(
    timeline: Timeline | list[MeasureInfo],
    beat_harm: np.ndarray,
    beat_bass: np.ndarray,
    profile: GenreProfile,
    *,
    initial_key: KeyInfo | None = None,
    harm_dist: np.ndarray | None = None,
    bass_dist: np.ndarray | None = None,
    measure_dists: np.ndarray | None = None,
    explicit_key_regions: list[KeyRegion] | None = None,
    prefer_flats: bool | None = None,
) -> tuple[KeyInfo, list[ChordEvent], list[KeyRegion]]:
    """Decode beat-level chords, inversions, global key, and local key regions from beat chroma.

    Shared by both audio CQT extraction (`recognize_chords_and_key`) and symbolic MusicXML/MIDI
    extraction (`mir/symbolic.py`).
    """
    from music_vibe.mir.key_regions import estimate_key_regions_from_measure_chroma

    measures = timeline.measures if isinstance(timeline, Timeline) else timeline
    slots, beats_per_bar = _beat_slots(timeline)
    pref_flats = (profile.id in {"jazz", "rnb_neosoul"}) if prefer_flats is None else prefer_flats

    if not measures or not slots or beat_harm.shape[0] == 0:
        fallback = initial_key or KeyInfo(
            tonic="Bb" if profile.id == "jazz" else "C", mode="major", confidence=0.0
        )
        return fallback, [], []

    n_beats = len(slots)
    if initial_key is not None:
        key_info = initial_key
    else:
        key_info = estimate_global_key_from_chroma(
            beat_harm.T,
            bass_chroma=beat_bass.T if beat_bass.size > 0 else None,
            prefer_flats=pref_flats,
        )
    use_flats = key_info.tonic in FLAT_KEY_TONICS or key_info.label in FLAT_KEY_TONICS or pref_flats

    qualities = JAZZ_QUALITIES if profile.chord_vocabulary == "jazz_full" else POP_QUALITIES
    candidates: list[tuple[int, ChordQualitySpec, np.ndarray]] = [
        (root_pc, spec, _build_template(root_pc, spec))
        for root_pc in range(12)
        for spec in qualities
    ]
    n_states = len(candidates)

    # Emission score matrix (n_beats x n_states); completely silent beats stay neutral (0.0)
    scores = np.zeros((n_beats, n_states), dtype=np.float64)
    for b_idx in range(n_beats):
        if float(np.max(beat_harm[b_idx])) < 1e-8:
            continue
        for s_idx, (root_pc, spec, tmpl) in enumerate(candidates):
            scores[b_idx, s_idx] = _score_candidate(
                beat_harm[b_idx], beat_bass[b_idx], root_pc, spec, tmpl
            )

    # Metrically-aware Viterbi: staying is free, changing costs a position-dependent penalty
    dp = np.zeros_like(scores)
    backptr = np.zeros((n_beats, n_states), dtype=np.int32)
    dp[0] = scores[0]
    for t in range(1, n_beats):
        pen = _change_penalty(slots[t].beat_in_measure, beats_per_bar)
        prev_best = int(np.argmax(dp[t - 1]))
        switch_val = float(dp[t - 1, prev_best]) - pen
        stay = dp[t - 1]
        use_stay = stay >= switch_val
        dp[t] = np.where(use_stay, stay, switch_val) + scores[t]
        backptr[t] = np.where(use_stay, np.arange(n_states), prev_best)

    path = [0] * n_beats
    path[-1] = int(np.argmax(dp[-1]))
    for t in range(n_beats - 2, -1, -1):
        path[t] = int(backptr[t + 1, path[t + 1]])

    # Merge beats into runs of the same chord
    runs: list[tuple[int, int, int]] = []  # (state, first beat, last beat)
    start = 0
    for t in range(1, n_beats + 1):
        if t == n_beats or path[t] != path[start]:
            runs.append((path[start], start, t - 1))
            start = t

    chords: list[ChordEvent] = []
    for state, b0, b1 in runs:
        # Skip completely silent runs (e.g. empty pickup rests in a score)
        if float(np.max(beat_harm[b0 : b1 + 1])) < 1e-8:
            continue
        root_pc, spec, _ = candidates[state]
        root_name = _spell_pc(root_pc, use_flats)
        chord_pcs_int = [(root_pc + iv) % 12 for iv in spec.intervals]
        pitch_classes = [_spell_pc(p, use_flats) for p in chord_pcs_int]

        # Confidence: mean per-beat margin of the chosen chord over the best alternative chord
        margins = []
        for t in range(b0, b1 + 1):
            if float(np.max(beat_harm[t])) < 1e-8:
                continue
            row = scores[t]
            alt = float(np.max(np.delete(row, state)))
            margins.append(float(row[state]) - alt)
        margin = float(np.mean(margins)) if margins else 0.0
        confidence = round(float(np.clip(1.0 - np.exp(-max(margin, 0.0) / 0.08), 0.0, 1.0)), 3)

        # Bass note over the whole run (only trust a clearly dominant bass pitch class)
        bass_vec = np.mean(beat_bass[b0 : b1 + 1], axis=0)
        bass_pc: int | None = None
        if float(np.max(bass_vec)) > 0.2:
            order = np.argsort(bass_vec)[::-1]
            top, second = float(bass_vec[order[0]]), float(bass_vec[order[1]])
            if top >= 1.15 * second or int(order[0]) == root_pc:
                bass_pc = int(order[0])
        # Only treat as slash/inversion when the root is weak in the bass
        if bass_pc is not None and bass_pc != root_pc:
            bass_max = float(np.max(bass_vec)) + 1e-8
            if float(bass_vec[root_pc]) / bass_max > 0.75:
                bass_pc = root_pc
        inversion = _inversion_for_bass(bass_pc, root_pc, spec.intervals)
        if inversion is None:
            inversion, bass_pc = 0, root_pc  # non-chord-tone bass not yet modelled -> root position
        bass_name = _spell_pc(bass_pc if bass_pc is not None else root_pc, use_flats)
        symbol = f"{root_name}{spec.suffix}"
        if inversion:
            symbol = f"{symbol}/{bass_name}"

        # Split the run at barlines; parts after the first are bar-line continuations
        pieces: list[tuple[int, int]] = []
        piece_start = b0
        for t in range(b0 + 1, b1 + 1):
            if slots[t].measure != slots[t - 1].measure:
                pieces.append((piece_start, t - 1))
                piece_start = t
        pieces.append((piece_start, b1))

        for p_idx, (p0, p1) in enumerate(pieces):
            first, last = slots[p0], slots[p1]
            beat_pos = float(first.beat_in_measure)
            cid = f"ch_{first.measure:02d}" if beat_pos == 1.0 else f"ch_{first.measure:02d}_b{int(beat_pos)}"
            chords.append(
                ChordEvent(
                    id=cid,
                    measure=first.measure,
                    beat=beat_pos,
                    start_sec=round(first.start_sec, 3),
                    end_sec=round(last.end_sec, 3),
                    symbol=symbol,
                    root=root_name,
                    quality=spec.quality,
                    bass=bass_name,
                    pitch_classes=pitch_classes,
                    key_context=key_info.label,
                    duration_beats=float(p1 - p0 + 1),
                    inversion=inversion,
                    is_continuation=p_idx > 0,
                    confidence=confidence,
                )
            )

    # Make sure the measure end time is used for the final event of each bar
    measure_end = {m.number: m.end_sec for m in measures}
    for i, ch in enumerate(chords):
        nxt = chords[i + 1] if i + 1 < len(chords) else None
        if nxt is None or nxt.measure != ch.measure:
            ch.end_sec = round(measure_end.get(ch.measure, ch.end_sec), 3)

    if harm_dist is None:
        h_raw = np.mean(beat_harm, axis=0)
        harm_dist = h_raw / max(float(np.linalg.norm(h_raw)), 1e-8)
    if bass_dist is None:
        bass_dist = np.mean(beat_bass, axis=0) if beat_bass.size > 0 else np.zeros(12)
    bass_norm = float(np.linalg.norm(bass_dist))
    pc_dist = (0.68 * harm_dist + 0.32 * (bass_dist / bass_norm)) if bass_norm > 1e-8 else harm_dist
    changes = [c for c in chords if not c.is_continuation]

    if initial_key is None or initial_key.confidence is None or initial_key.confidence < 0.99:
        key_info = _refine_key_with_cadences(key_info, changes, pc_dist, prefer_flats=pref_flats)
    if key_info.confidence is None:
        key_info = key_info.model_copy(update={"confidence": 0.5})

    if explicit_key_regions:
        key_regions = explicit_key_regions
    else:
        if measure_dists is None:
            measure_dists = np.zeros((len(measures), 12))
            m_index = {m.number: i for i, m in enumerate(measures)}
            counts = np.zeros(len(measures))
            m_harm = np.zeros((len(measures), 12))
            m_bass = np.zeros((len(measures), 12))
            for b_idx, slot in enumerate(slots):
                mi = m_index.get(slot.measure)
                if mi is not None:
                    m_harm[mi] += beat_harm[b_idx]
                    m_bass[mi] += beat_bass[b_idx]
                    counts[mi] += 1.0
            for mi in range(len(measures)):
                if counts[mi] > 0:
                    hn = m_harm[mi] / max(float(np.linalg.norm(m_harm[mi])), 1e-8)
                    bn = m_bass[mi] / max(float(np.linalg.norm(m_bass[mi])), 1e-8)
                    measure_dists[mi] = 0.68 * hn + 0.32 * bn
        key_regions = estimate_key_regions_from_measure_chroma(
            measures,
            measure_dists,
            global_key=key_info,
            chords=changes,
            prefer_flats=pref_flats,
        )

    region_labels = {r.label for r in key_regions}
    if len(key_regions) > 1 and key_info.label not in region_labels:
        # Whole-song chroma of a modulating piece can point to a key no section is in
        # (C major + D major -> G major); use the longest local key instead (ties: earliest).
        longest = max(key_regions, key=lambda r: (r.end_sec - r.start_sec, -r.start_sec))
        key_info = KeyInfo(tonic=longest.tonic, mode=longest.mode, confidence=longest.confidence)
    for ch in chords:
        region = next(
            (r for r in key_regions if r.start_measure <= ch.measure <= r.end_measure), None
        )
        ch.key_context = region.label if region else key_info.label

    return key_info, chords, key_regions


def recognize_chords_and_key(
    prepared: PreparedAudio,
    stems: StemBundle,
    timeline: Timeline | list[MeasureInfo],
    profile: GenreProfile,
) -> tuple[KeyInfo, list[ChordEvent], list[KeyRegion]]:
    """Recognize beat-level chords, inversions, global key, and local key regions.

    Chords are decoded per beat (CQT chroma + bass chroma templates) with a metrically-aware
    Viterbi, then merged into chord-change events. Events are split at barlines so every bar
    carries a symbol; the re-stated part of a held chord is flagged ``is_continuation``.
    """
    sr = prepared.sample_rate
    y_harm, _ = librosa.load(str(stems.harmony_path), sr=sr, mono=True)
    y_bass, _ = librosa.load(str(stems.bass_path), sr=sr, mono=True)
    measures = timeline.measures if isinstance(timeline, Timeline) else timeline

    hop = 512
    if y_harm.size < 2048 or float(np.max(np.abs(y_harm))) < 1e-5:
        key_info = KeyInfo(tonic="Bb" if profile.id == "jazz" else "C", mode="major", confidence=0.0)
        return key_info, [], []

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

    slots, _ = _beat_slots(timeline)
    if not measures or not slots:
        return key_info, [], []

    n_frames = chroma_harm.shape[1]

    def span_mean(chroma: np.ndarray, t0: float, t1: float) -> np.ndarray:
        f0 = int(librosa.time_to_frames(t0, sr=sr, hop_length=hop))
        f1 = max(f0 + 1, int(librosa.time_to_frames(t1, sr=sr, hop_length=hop)))
        f0 = min(f0, chroma.shape[1] - 1)
        f1 = min(f1, chroma.shape[1])
        return np.mean(chroma[:, f0:f1], axis=1) if f1 > f0 else np.zeros(12)

    n_beats = len(slots)
    beat_harm = np.zeros((n_beats, 12))
    beat_bass = np.zeros((n_beats, 12))
    for b_idx, slot in enumerate(slots):
        if int(librosa.time_to_frames(slot.start_sec, sr=sr, hop_length=hop)) >= n_frames:
            beat_harm[b_idx] = beat_harm[b_idx - 1] if b_idx else 0.0
            beat_bass[b_idx] = beat_bass[b_idx - 1] if b_idx else 0.0
        else:
            beat_harm[b_idx] = span_mean(chroma_harm, slot.start_sec, slot.end_sec)
            beat_bass[b_idx] = span_mean(chroma_bass, slot.start_sec, slot.end_sec)

    harm_dist = np.mean(chroma_harm, axis=1)
    harm_dist = harm_dist / max(float(np.linalg.norm(harm_dist)), 1e-8)
    bass_dist = np.mean(chroma_bass, axis=1) if chroma_bass.size > 0 else np.zeros(12)

    measure_dists = np.zeros((len(measures), 12))
    for i, m in enumerate(measures):
        h = span_mean(chroma_harm, m.start_sec, m.end_sec)
        b = span_mean(chroma_bass, m.start_sec, m.end_sec) if chroma_bass.size > 0 else np.zeros(12)
        hn = h / max(float(np.linalg.norm(h)), 1e-8)
        bn = b / max(float(np.linalg.norm(b)), 1e-8)
        measure_dists[i] = 0.68 * hn + 0.32 * bn

    return decode_chords_and_keys_from_beat_chroma(
        timeline,
        beat_harm,
        beat_bass,
        profile,
        initial_key=key_info,
        harm_dist=harm_dist,
        bass_dist=bass_dist,
        measure_dists=measure_dists,
        prefer_flats=prefer_flats,
    )
