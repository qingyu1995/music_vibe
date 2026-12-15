"""Beat, tempo, swing-ratio estimation, and structural form segmentation."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import librosa
import numpy as np

from music_vibe.mir.audio_prep import PreparedAudio
from music_vibe.profiles.base import GenreProfile
from music_vibe.theory.ir import (
    BeatEvent,
    FeelInfo,
    MeasureInfo,
    SectionInfo,
    Timeline,
    VisualFocusMode,
)


def _estimate_swing_ratio(
    onset_env: np.ndarray,
    beat_frames: np.ndarray,
    *,
    profile: GenreProfile,
) -> FeelInfo:
    """Measure average fractional position of off-beat 8th-note peaks between consecutive beats."""
    if len(beat_frames) < 4:
        return FeelInfo(
            type="swing" if profile.swing_expected else "straight",
            swing_ratio=0.62 if profile.swing_expected else 0.50,
        )

    ratios: list[float] = []
    for i in range(len(beat_frames) - 1):
        f0 = int(beat_frames[i])
        f1 = int(beat_frames[i + 1])
        span = f1 - f0
        if span < 6:
            continue
        # Search interior window [0.35, 0.78] of the beat interval for the strongest off-beat onset
        lo = f0 + int(span * 0.35)
        hi = f0 + int(span * 0.78)
        if hi <= lo or hi >= len(onset_env):
            continue
        seg = onset_env[lo:hi]
        if seg.size == 0 or float(np.max(seg)) < float(np.median(onset_env)) * 1.15:
            continue
        peak_idx = int(np.argmax(seg))
        frac = ((lo + peak_idx) - f0) / float(span)
        ratios.append(frac)

    if len(ratios) < 3:
        return FeelInfo(
            type="swing" if profile.swing_expected else "straight",
            swing_ratio=0.62 if profile.swing_expected else 0.50,
        )

    median_ratio = float(np.clip(np.median(ratios), 0.50, 0.72))
    if median_ratio >= 0.57:
        return FeelInfo(type="swing", swing_ratio=round(median_ratio, 3))
    return FeelInfo(type="straight", swing_ratio=round(median_ratio, 3))


def extract_rhythm_and_timeline(
    prepared: PreparedAudio,
    drums_path: Path,
    profile: GenreProfile,
    *,
    beats_per_bar: int | None = None,
) -> tuple[float, FeelInfo, Timeline]:
    """Track beats, tempo, swing feel, meter, downbeats, and measure boundaries from audio.

    ``beats_per_bar=None`` auto-detects 4/4 vs 3/4; pass an int to force a meter.
    """
    sr = prepared.sample_rate
    y_full, _ = librosa.load(str(prepared.mono_path), sr=sr, mono=True)
    y_drums, _ = (
        librosa.load(str(drums_path), sr=sr, mono=True)
        if drums_path.exists()
        else (y_full, sr)
    )

    hop_length = 512
    # Blend full-mix and drum onset envelopes so beat tracking works on both acoustic & full-band tracks
    onset_full = librosa.onset.onset_strength(y=y_full, sr=sr, hop_length=hop_length)
    onset_drums = librosa.onset.onset_strength(y=y_drums, sr=sr, hop_length=hop_length)
    onset_env = 0.65 * onset_full + 0.35 * onset_drums

    start_bpm = 132.0 if profile.swing_expected else 118.0
    if float(np.max(onset_env)) > 1e-4 and prepared.duration_sec >= 2.0:
        tempo_raw, beat_frames = librosa.beat.beat_track(
            onset_envelope=onset_env,
            sr=sr,
            hop_length=hop_length,
            start_bpm=start_bpm,
            tightness=100,
        )
        bpm = float(np.asarray(tempo_raw).reshape(-1)[0])
        if bpm < 55.0:
            bpm *= 2.0
        elif bpm > 210.0:
            bpm /= 2.0
        beat_times = librosa.frames_to_time(beat_frames, sr=sr, hop_length=hop_length).tolist()
    else:
        bpm = start_bpm
        beat_frames = np.array([], dtype=int)
        beat_times = []

    # Fallback / regularization if clip is very short or quiet
    sec_per_beat = 60.0 / max(bpm, 60.0)
    min_bar = beats_per_bar or 4
    if len(beat_times) < min_bar:
        n_beats = max(min_bar * 2, round(max(prepared.duration_sec, 4.0) / sec_per_beat))
        beat_times = [round(i * sec_per_beat, 3) for i in range(n_beats)]
    else:
        # Back-fill missed opening downbeat(s) so bar 1 stays phase-aligned to t=0
        while beat_times[0] >= 0.65 * sec_per_beat:
            prev_bt = round(max(0.0, beat_times[0] - sec_per_beat), 3)
            if prev_bt >= beat_times[0] - 1e-3:
                break
            beat_times.insert(0, prev_bt)
        # Ensure beat grid covers through the end of the track cleanly
        while beat_times[-1] + sec_per_beat < prepared.duration_sec - 0.15:
            beat_times.append(round(beat_times[-1] + sec_per_beat, 3))

    feel = _estimate_swing_ratio(onset_env, beat_frames, profile=profile)

    if beats_per_bar is None:
        meter_est = estimate_meter_and_downbeats(beat_times, y_full, sr, hop_length=hop_length)
    else:
        meter_est = estimate_meter_and_downbeats(
            beat_times, y_full, sr, hop_length=hop_length, candidate_meters=(beats_per_bar,)
        )

    timeline = build_timeline_from_beats(
        beat_times,
        beats_per_bar=meter_est.beats_per_bar,
        pickup_beats=meter_est.pickup_beats,
        duration_sec=prepared.duration_sec,
        sec_per_beat=sec_per_beat,
    )
    timeline.meter_confidence = meter_est.meter_confidence
    timeline.downbeat_confidence = meter_est.downbeat_confidence
    return round(bpm, 1), feel, timeline


@dataclass(frozen=True)
class MeterEstimate:
    beats_per_bar: int
    pickup_beats: int
    meter_confidence: float
    downbeat_confidence: float


def _beat_sync_mean(feature: np.ndarray, frames: np.ndarray) -> np.ndarray:
    """Average a (d, T) feature over each inter-beat span -> (d, n_beats)."""
    n_frames = feature.shape[1]
    out = np.zeros((feature.shape[0], len(frames)), dtype=np.float64)
    for i, f0 in enumerate(frames):
        f0 = int(min(max(f0, 0), n_frames - 1))
        f1 = int(frames[i + 1]) if i + 1 < len(frames) else n_frames
        f1 = int(min(max(f1, f0 + 1), n_frames))
        out[:, i] = np.mean(feature[:, f0:f1], axis=1)
    return out


def _zscore(x: np.ndarray, min_sd: float = 1e-9) -> np.ndarray:
    """Standardize; `min_sd` keeps near-constant (evidence-free) signals from being blown up."""
    sd = max(float(np.std(x)), min_sd)
    return (x - float(np.mean(x))) / sd if sd > 1e-9 else np.zeros_like(x)


def estimate_meter_and_downbeats(
    beat_times: list[float],
    y: np.ndarray,
    sr: int,
    *,
    hop_length: int = 512,
    candidate_meters: tuple[int, ...] = (4, 3),
) -> MeterEstimate:
    """Pick beats-per-bar and the downbeat phase from beat-synchronous accent evidence.

    Downbeats are where (a) harmony tends to change (chroma novelty), (b) the bass/kick
    re-articulates (low-band onset), and (c) the overall accent is strongest. Every candidate
    (meter, phase) is scored by the contrast between its downbeats and its other beats; 4/4 is
    preferred unless triple meter is clearly better. Beats before the first chosen downbeat
    form the pickup (anacrusis).
    """
    n = len(beat_times)
    default = MeterEstimate(candidate_meters[0], 0, 0.0, 0.0)
    if n < 2 * max(candidate_meters) or y.size < 2048:
        return default

    frames = librosa.time_to_frames(np.asarray(beat_times), sr=sr, hop_length=hop_length)
    chroma = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=hop_length)
    onset = librosa.onset.onset_strength(y=y, sr=sr, hop_length=hop_length)
    low_onset = librosa.onset.onset_strength(
        y=y, sr=sr, hop_length=hop_length, fmax=180.0, n_mels=32
    )
    rms = librosa.feature.rms(y=y, hop_length=hop_length)[0]

    beat_chroma = _beat_sync_mean(chroma, frames)
    norms = np.linalg.norm(beat_chroma, axis=0) + 1e-9
    unit = beat_chroma / norms
    novelty = np.zeros(n)
    novelty[1:] = 1.0 - np.sum(unit[:, 1:] * unit[:, :-1], axis=0)

    def at_beat(env: np.ndarray) -> np.ndarray:
        idx = np.clip(frames, 0, len(env) - 1)
        # Small tolerance window around the tracked beat
        return np.array([float(np.max(env[max(0, i - 2) : i + 3])) for i in idx])

    low_at, on_at = at_beat(low_onset), at_beat(onset)
    accent = (
        0.55 * _zscore(novelty, min_sd=0.03)
        + 0.30 * _zscore(low_at, min_sd=0.15 * float(np.mean(low_at)) + 1e-6)
        + 0.15 * _zscore(on_at, min_sd=0.15 * float(np.mean(on_at)) + 1e-6)
    )

    # Ignore leading silence when deciding where the music (and the first downbeat) starts
    beat_rms = np.array([float(rms[min(int(f), len(rms) - 1)]) for f in frames])
    loud = beat_rms > 0.1 * (float(np.max(beat_rms)) + 1e-9)
    first_active = int(np.argmax(loud)) if np.any(loud) else 0
    active = np.arange(n) >= first_active

    scores: dict[tuple[int, int], float] = {}
    for meter in candidate_meters:
        for phase in range(meter):
            is_db = ((np.arange(n) - phase) % meter == 0) & active
            others = (~is_db) & active
            if is_db.sum() < 2 or others.sum() < 2:
                continue
            scores[(meter, phase)] = float(np.mean(accent[is_db]) - np.mean(accent[others]))
    if not scores:
        return default

    best_by_meter = {
        m: max(((p, s) for (mm, p), s in scores.items() if mm == m), key=lambda t: t[1])
        for m in {k[0] for k in scores}
    }
    chosen = candidate_meters[0]
    if len(best_by_meter) > 1:
        primary = best_by_meter[candidate_meters[0]][1]
        for m in candidate_meters[1:]:
            if m in best_by_meter and best_by_meter[m][1] > primary * 1.25 + 0.08:
                chosen = m
    other_best = max((s for m, (_, s) in best_by_meter.items() if m != chosen), default=0.0)
    chosen_phase, chosen_score = best_by_meter[chosen]

    meter_conf = float(np.clip((chosen_score - other_best) / (abs(chosen_score) + 0.25), 0.0, 1.0))
    if len(best_by_meter) == 1:
        meter_conf = 1.0
    phase_scores = sorted((s for (m, _), s in scores.items() if m == chosen), reverse=True)
    second_phase = phase_scores[1] if len(phase_scores) > 1 else 0.0
    db_conf = float(np.clip((chosen_score - second_phase) / (abs(chosen_score) + 0.25), 0.0, 1.0))

    # Prior: music usually starts on a downbeat. Only declare a pickup when its phase clearly
    # beats the "no pickup" phase (otherwise static or ambiguous material grows a fake anacrusis).
    no_pickup_phase = first_active % chosen
    if chosen_phase != no_pickup_phase:
        np_score = scores.get((chosen, no_pickup_phase))
        too_short = (n - first_active) < 3 * chosen
        # A half-bar shift (beat 3 heard as beat 1 in 4/4) is the classic confusion when the
        # harmony changes twice per bar, so it needs a much larger margin.
        half_bar = chosen % 2 == 0 and (chosen_phase - no_pickup_phase) % chosen == chosen // 2
        margin = 0.45 if half_bar else 0.20
        if too_short or (
            np_score is not None and (chosen_score - np_score < margin or chosen_score < 0.30)
        ):
            chosen_phase = no_pickup_phase
            db_conf = min(db_conf, 0.3)

    # First downbeat at/after the musical onset; everything before it is pickup (or silence)
    first_db = first_active + ((chosen_phase - first_active) % chosen)
    return MeterEstimate(
        beats_per_bar=chosen,
        pickup_beats=int(first_db),
        meter_confidence=round(meter_conf, 3),
        downbeat_confidence=round(db_conf, 3),
    )


def build_timeline_from_beats(
    beat_times: list[float],
    *,
    beats_per_bar: int,
    pickup_beats: int,
    duration_sec: float,
    sec_per_beat: float,
) -> Timeline:
    """Group beats into bars. Beats before the first downbeat form pickup bar 0 (score convention)."""
    beats: list[BeatEvent] = []
    measures: list[MeasureInfo] = []
    ts = f"{beats_per_bar}/4"

    def bar_end(next_idx: int, start_sec: float, n_beats: int) -> float:
        if next_idx < len(beat_times):
            return round(float(beat_times[next_idx]), 3)
        return round(max(duration_sec, start_sec + n_beats * sec_per_beat), 3)

    groups: list[tuple[int, int, bool]] = []  # (measure number, first beat index, is_pickup)
    if pickup_beats > 0:
        groups.append((0, 0, True))
    idx = pickup_beats
    number = 1
    while idx < len(beat_times):
        groups.append((number, idx, False))
        idx += beats_per_bar
        number += 1

    for g_i, (number, b_start, is_pickup) in enumerate(groups):
        b_stop = groups[g_i + 1][1] if g_i + 1 < len(groups) else len(beat_times)
        b_slice = beat_times[b_start:b_stop]
        if not b_slice:
            continue
        start_sec = round(float(b_slice[0]), 3)
        measures.append(
            MeasureInfo(
                number=number,
                start_sec=start_sec,
                end_sec=bar_end(b_stop, start_sec, len(b_slice)),
                time_signature=ts,
                key="",
                is_pickup=is_pickup,
            )
        )
        # Pickup beats are counted from the end of the bar (e.g. a 1-beat pickup in 4/4 is beat 4)
        offset = max(0, beats_per_bar - len(b_slice)) if is_pickup else 0
        for j, bt in enumerate(b_slice):
            beat_in_bar = offset + j + 1
            beats.append(
                BeatEvent(
                    index=b_start + j,
                    time_sec=round(float(bt), 3),
                    measure=number,
                    beat_in_measure=beat_in_bar,
                    is_downbeat=(beat_in_bar == 1),
                )
            )

    return Timeline(
        beats=beats,
        measures=measures,
        beats_per_bar=beats_per_bar,
        pickup_beats=pickup_beats,
    )


def segment_form(
    prepared: PreparedAudio,
    measures: list[MeasureInfo],
    profile: GenreProfile,
    *,
    has_vocals: bool,
) -> list[SectionInfo]:
    """Segment measures into Pop (Verse/Chorus/Bridge) or Jazz (Head/Solo) sections."""
    if not measures:
        return []

    n_bars = len(measures)
    if n_bars <= 4:
        return [
            SectionInfo(
                id="sec_1",
                label="Head (A1)" if profile.id == "jazz" else "Main Section",
                start_measure=measures[0].number,
                end_measure=measures[-1].number,
                start_sec=measures[0].start_sec,
                end_sec=measures[-1].end_sec,
                recommended_visual_focus=(
                    "vocal_performance" if has_vocals else profile.default_visual_focus
                ),
            )
        ]

    sr = prepared.sample_rate
    y, _ = librosa.load(str(prepared.mono_path), sr=sr, mono=True)
    hop = 512
    chroma = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=hop)
    mfcc = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=8, hop_length=hop)
    rms = librosa.feature.rms(y=y, hop_length=hop)[0]

    # Aggregate bar-level feature vectors for structural clustering
    bar_feats = []
    bar_energy = []
    for m in measures:
        f0 = int(librosa.time_to_frames(m.start_sec, sr=sr, hop_length=hop))
        f1 = max(f0 + 1, int(librosa.time_to_frames(m.end_sec, sr=sr, hop_length=hop)))
        f0 = min(f0, chroma.shape[1] - 1)
        f1 = min(f1, chroma.shape[1])
        c_mean = np.mean(chroma[:, f0:f1], axis=1)
        m_mean = np.mean(mfcc[:, f0:f1], axis=1)
        e_mean = float(np.mean(rms[f0:f1])) if f1 > f0 else 0.0
        bar_feats.append(np.concatenate([c_mean, m_mean / 25.0, [e_mean * 5.0]]))
        bar_energy.append(e_mean)

    feat_matrix = np.asarray(bar_feats).T  # shape (features, n_bars)
    target_segments = min(max(2, n_bars // 4), 6)

    if n_bars >= 6:
        try:
            bounds = librosa.segment.agglomerative(feat_matrix, k=target_segments)
            bound_bars = sorted({int(b) for b in bounds if 0 <= int(b) < n_bars})
            if 0 not in bound_bars:
                bound_bars.insert(0, 0)
        except (ValueError, RuntimeError):
            step = max(2, n_bars // target_segments)
            bound_bars = list(range(0, n_bars, step))
    else:
        bound_bars = [0, n_bars // 2]

    # Build segments and label based on relative energy + position + genre conventions
    raw_segments: list[tuple[int, int, float]] = []
    for i, start_idx in enumerate(bound_bars):
        end_idx = (bound_bars[i + 1] - 1) if i + 1 < len(bound_bars) else (n_bars - 1)
        if end_idx < start_idx:
            continue
        seg_e = float(np.mean(bar_energy[start_idx : end_idx + 1]))
        raw_segments.append((start_idx, end_idx, seg_e))

    max_energy = max((e for _, _, e in raw_segments), default=1e-6) + 1e-8
    sections: list[SectionInfo] = []
    verse_n = 0
    chorus_n = 0
    jazz_labels = ["Head (A1)", "Head (A2)", "Bridge (B)", "Solo Chorus", "Head (A3)", "Outro"]

    for idx, (s_idx, e_idx, seg_e) in enumerate(raw_segments):
        rel_e = seg_e / max_energy
        if profile.id == "jazz":
            label = jazz_labels[idx % len(jazz_labels)]
            focus: VisualFocusMode = (
                "vocal_performance"
                if (has_vocals and idx == 0)
                else ("rhythm_tempo" if "Solo" in label else "chord_voicing")
            )
        else:
            if idx == 0 and rel_e < 0.72 and len(raw_segments) >= 3:
                label = "Intro"
                focus = "instrument_spotlight"
            elif idx == len(raw_segments) - 1 and rel_e < 0.75 and len(raw_segments) >= 4:
                label = "Outro"
                focus = "chord_voicing"
            elif rel_e >= 0.85:
                chorus_n += 1
                label = f"Chorus {chorus_n}"
                focus = "vocal_performance" if has_vocals else "melody_contour"
            elif idx == len(raw_segments) - 2 and len(raw_segments) >= 4:
                label = "Bridge"
                focus = "chord_voicing"
            else:
                verse_n += 1
                label = f"Verse {verse_n}"
                focus = "melody_contour"

        sections.append(
            SectionInfo(
                id=f"sec_{idx + 1}",
                label=label,
                start_measure=measures[s_idx].number,
                end_measure=measures[e_idx].number,
                start_sec=measures[s_idx].start_sec,
                end_sec=measures[e_idx].end_sec,
                recommended_visual_focus=focus,
            )
        )

    return sections
