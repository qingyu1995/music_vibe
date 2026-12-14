"""Tier 1 local laptop-safe acoustic vocal performance analyzer (pitch accuracy, vibrato, range, dynamics)."""

from __future__ import annotations

from pathlib import Path

import librosa
import numpy as np

from music_vibe.theory.ir import (
    MeasureInfo,
    VocalAnalysis,
    VocalEvent,
    VocalRange,
    VocalSummary,
)
from music_vibe.theory.music_utils import midi_to_pitch_name


def _measure_for_time(t: float, measures: list[MeasureInfo]) -> int:
    if not measures:
        return 1
    if t < measures[0].start_sec:
        return measures[0].number
    for m in measures:
        if m.start_sec <= t < m.end_sec:
            return m.number
    return measures[-1].number


def _detect_vibrato_in_segment(
    midi_segment: np.ndarray,
    frame_rate: float,
) -> tuple[float, float] | None:
    """Detect periodic vibrato (4.0–7.8 Hz) in a sustained voiced pitch segment.

    Returns (rate_hz, extent_cents_peak_to_peak) if clear vibrato is present, else None.
    """
    n = len(midi_segment)
    if n < int(frame_rate * 0.45):  # Require at least ~450ms of sustained singing
        return None

    # Convert to cents relative to linear trend (detrended so pitch scoops/glides don't fool FFT)
    x = np.arange(n, dtype=np.float64)
    cents = (midi_segment - np.mean(midi_segment)) * 100.0
    slope, intercept = np.polyfit(x, cents, 1)
    detrended = cents - (slope * x + intercept)

    std_cents = float(np.std(detrended))
    if std_cents < 8.0 or std_cents > 160.0:
        return None

    window = np.hanning(n)
    spectrum = np.abs(np.fft.rfft(detrended * window))
    freqs = np.fft.rfftfreq(n, d=1.0 / frame_rate)

    vib_mask = (freqs >= 4.0) & (freqs <= 7.8)
    if not np.any(vib_mask):
        return None

    vib_spec = spectrum[vib_mask]
    vib_freqs = freqs[vib_mask]
    peak_idx = int(np.argmax(vib_spec))
    peak_amp = float(vib_spec[peak_idx])
    peak_freq = float(vib_freqs[peak_idx])

    # Ensure vibrato band peak stands clearly above average non-DC energy
    total_non_dc = float(np.sum(spectrum[1:])) + 1e-8
    band_dominance = float(np.sum(vib_spec) / total_non_dc)
    if band_dominance < 0.25 or peak_amp < float(np.mean(spectrum[1:])) * 2.0:
        return None

    # Approximate peak-to-peak extent in cents from RMS of sinusoidal oscillation (2*sqrt(2)*std)
    extent_cents = round(float(2.0 * np.sqrt(2.0) * std_cents), 1)
    if extent_cents < 18.0:
        return None
    return round(peak_freq, 2), extent_cents


def analyze_vocal_stem(
    vocals_path: Path,
    measures: list[MeasureInfo],
    *,
    sr: int = 22050,
    has_vocals: bool = True,
) -> VocalAnalysis:
    """Extract intonation, vibrato, range/tessitura, dynamic range, and vocal events on CPU."""
    if not has_vocals or not vocals_path.exists():
        return VocalAnalysis(present=False)

    y, actual_sr = librosa.load(str(vocals_path), sr=sr, mono=True)
    if y.size < actual_sr // 2 or float(np.max(np.abs(y))) < 1e-4:
        return VocalAnalysis(present=False)

    hop = 512
    frame_rate = float(actual_sr) / float(hop)
    f0, voiced_flag, _ = librosa.pyin(
        y,
        fmin=float(librosa.note_to_hz("F2")),
        fmax=float(librosa.note_to_hz("C6")),
        sr=actual_sr,
        hop_length=hop,
    )
    times = librosa.frames_to_time(np.arange(len(f0)), sr=actual_sr, hop_length=hop)
    rms = librosa.feature.rms(y=y, frame_length=2048, hop_length=hop)[0]
    rms_db = 20.0 * np.log10(np.maximum(rms, 1e-6))
    centroid = librosa.feature.spectral_centroid(y=y, sr=actual_sr, hop_length=hop)[0]

    valid_mask = voiced_flag & ~np.isnan(f0) & (f0 > 0)
    if int(np.sum(valid_mask)) < 8:
        return VocalAnalysis(present=False)

    midi_all = np.where(valid_mask, librosa.hz_to_midi(np.where(valid_mask, f0, 440.0)), np.nan)
    voiced_midi = midi_all[valid_mask]

    # Vocal range & tessitura (15th-85th percentile)
    low_m = round(float(np.percentile(voiced_midi, 2)))
    high_m = round(float(np.percentile(voiced_midi, 98)))
    tess_lo = round(float(np.percentile(voiced_midi, 15)))
    tess_hi = round(float(np.percentile(voiced_midi, 85)))

    # Intonation accuracy measured on vibrato-smoothed pitch center (~0.25s moving median)
    # so healthy periodic vibrato around the true pitch is not penalized as out-of-tune
    from scipy.ndimage import median_filter

    smooth_k = max(3, round(frame_rate * 0.25) | 1)
    smoothed_voiced = median_filter(voiced_midi, size=min(smooth_k, len(voiced_midi)))
    cents_err = np.abs((smoothed_voiced - np.round(smoothed_voiced)) * 100.0)
    median_cents_err = float(np.median(cents_err))
    pitch_accuracy = round(float(np.clip(1.0 - (median_cents_err / 55.0), 0.5, 0.99)), 3)

    # Dynamic range over voiced frames
    voiced_db = rms_db[: len(valid_mask)][valid_mask]
    dyn_range = round(float(np.percentile(voiced_db, 95) - np.percentile(voiced_db, 15)), 1) if voiced_db.size > 4 else 0.0

    # Find sustained contiguous voiced segments for vibrato & climax analysis
    events: list[VocalEvent] = []
    vib_rates: list[float] = []
    seg_start: int | None = None
    segments: list[tuple[int, int]] = []

    for i, is_v in enumerate(valid_mask):
        if is_v and seg_start is None:
            seg_start = i
        elif not is_v and seg_start is not None:
            if i - seg_start >= int(frame_rate * 0.35):
                segments.append((seg_start, i))
            seg_start = None
    if seg_start is not None and len(valid_mask) - seg_start >= int(frame_rate * 0.35):
        segments.append((seg_start, len(valid_mask)))

    # 1. Scan segments for vibrato
    for s0, s1 in segments:
        seg_midi = midi_all[s0:s1]
        vib = _detect_vibrato_in_segment(seg_midi, frame_rate)
        if vib:
            rate_hz, extent_cents = vib
            vib_rates.append(rate_hz)
            t0, t1 = float(times[s0]), float(times[min(s1 - 1, len(times) - 1)])
            m0 = _measure_for_time(t0, measures)
            m1 = max(m0, _measure_for_time(t1, measures))
            peak_note = midi_to_pitch_name(round(float(np.max(seg_midi))))
            seg_db = round(float(np.mean(rms_db[s0:s1])), 1)
            if len(events) < 3:
                events.append(
                    VocalEvent(
                        id=f"voc_vib_{len(events) + 1:02d}",
                        measure_range=(m0, m1),
                        time_range=(round(t0, 2), round(t1, 2)),
                        technique="sustained_vibrato",
                        metrics={
                            "peak_pitch": peak_note,
                            "vibrato_hz": rate_hz,
                            "vibrato_cents": extent_cents,
                            "dynamic_db": seg_db,
                        },
                        critique=(
                            f"Controlled {rate_hz:.1f} Hz vibrato (±{extent_cents / 2:.0f} cents) on sustained "
                            f"{peak_note} phrase (m.{m0}–{m1})."
                        ),
                    )
                )

    # 2. Identify the highest-energy upper-register climax phrase
    if segments:
        best_seg = max(
            segments,
            key=lambda ab: float(np.mean(rms_db[ab[0] : ab[1]])) + 0.35 * float(np.max(midi_all[ab[0] : ab[1]])),
        )
        s0, s1 = best_seg
        t0, t1 = float(times[s0]), float(times[min(s1 - 1, len(times) - 1)])
        m0 = _measure_for_time(t0, measures)
        m1 = max(m0, _measure_for_time(t1, measures))
        peak_note = midi_to_pitch_name(round(float(np.max(midi_all[s0:s1]))))
        seg_db = round(float(np.mean(rms_db[s0:s1])), 1)
        seg_cent = round(float(np.mean(centroid[s0:s1])), 0)
        is_bright_belt = seg_cent >= 1500.0 and seg_db >= float(np.percentile(voiced_db, 70))
        technique = "belted_climax" if is_bright_belt else "expressive_peak_phrase"
        events.append(
            VocalEvent(
                id="voc_climax_01",
                measure_range=(m0, m1),
                time_range=(round(t0, 2), round(t1, 2)),
                technique=technique,
                metrics={
                    "peak_pitch": peak_note,
                    "dynamic_db": seg_db,
                    "spectral_centroid_hz": seg_cent,
                },
                critique=(
                    f"Dynamic vocal peak reaching {peak_note} ({seg_db:.1f} dBFS, brightness {seg_cent:.0f} Hz) "
                    f"at m.{m0}–{m1}."
                ),
            )
        )

    avg_vib = round(float(np.mean(vib_rates)), 2) if vib_rates else 0.0
    return VocalAnalysis(
        present=True,
        range=VocalRange(
            low=midi_to_pitch_name(low_m),
            high=midi_to_pitch_name(high_m),
            tessitura=f"{midi_to_pitch_name(tess_lo)}–{midi_to_pitch_name(tess_hi)}",
        ),
        overall_summary=VocalSummary(
            pitch_accuracy_score=pitch_accuracy,
            vibrato_avg_rate_hz=avg_vib,
            dynamic_range_db=dyn_range,
            critic_backend="local_acoustics",
        ),
        events=events,
    )
