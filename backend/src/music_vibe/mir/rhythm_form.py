"""Beat, tempo, swing-ratio estimation, and structural form segmentation."""

from __future__ import annotations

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
    beats_per_bar: int = 4,
) -> tuple[float, FeelInfo, Timeline]:
    """Track beats, tempo, swing feel, and measure boundaries from audio."""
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
    if len(beat_times) < beats_per_bar:
        n_beats = max(beats_per_bar * 2, round(max(prepared.duration_sec, 4.0) / sec_per_beat))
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

    beats: list[BeatEvent] = []
    measures: list[MeasureInfo] = []
    total_bars = max(1, (len(beat_times) + beats_per_bar - 1) // beats_per_bar)

    for bar_idx in range(total_bars):
        b_start = bar_idx * beats_per_bar
        b_slice = beat_times[b_start : b_start + beats_per_bar]
        if not b_slice:
            break
        start_sec = round(float(b_slice[0]), 3)
        if b_start + beats_per_bar < len(beat_times):
            end_sec = round(float(beat_times[b_start + beats_per_bar]), 3)
        else:
            end_sec = round(max(prepared.duration_sec, start_sec + len(b_slice) * sec_per_beat), 3)

        measures.append(
            MeasureInfo(
                number=bar_idx + 1,
                start_sec=start_sec,
                end_sec=end_sec,
                time_signature=f"{beats_per_bar}/4",
                key="",
            )
        )
        for beat_in_bar, bt in enumerate(b_slice, start=1):
            beats.append(
                BeatEvent(
                    index=b_start + beat_in_bar - 1,
                    time_sec=round(float(bt), 3),
                    measure=bar_idx + 1,
                    beat_in_measure=beat_in_bar,
                    is_downbeat=(beat_in_bar == 1),
                )
            )

    return round(bpm, 1), feel, Timeline(beats=beats, measures=measures)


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
                start_measure=1,
                end_measure=n_bars,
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
