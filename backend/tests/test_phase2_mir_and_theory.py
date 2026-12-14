"""Phase 2 tests: Real audio MIR, Pop/Jazz chord & theory passes, FFT vibrato vocal acoustics, and Tier 2 critics."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

from music_vibe.config import Settings
from music_vibe.llm.vocal_critic import (
    GeminiMultimodalVocalCritic,
    LocalAcousticsVocalCritic,
    VocalCriticVLLMRunner,
    create_vocal_critic,
)
from music_vibe.mir import LocalPythonMIRRunner
from music_vibe.mir.vocal_acoustics import analyze_vocal_stem
from music_vibe.profiles import create_default_profile_registry
from music_vibe.theory.ir import (
    ChordEvent,
    KeyInfo,
    MeasureInfo,
    MusicalIR,
    Timeline,
    TrackMetadata,
)
from music_vibe.theory.registry import create_default_analyzer_registry


def _midi_hz(midi: float) -> float:
    return 440.0 * (2.0 ** ((midi - 69.0) / 12.0))


def _synthesize_pop_vocal_wav(path: Path, sr: int = 22050) -> None:
    """Synthesize an 8-second 120 BPM Pop track (G - D - Em - Cm) + centered vocal melody with 5.5 Hz vibrato."""
    bar_sec = 2.0  # 120 BPM, 4/4 -> 2.0s per bar
    chords_midi = [
        [43, 55, 59, 62],  # G major
        [50, 57, 62, 66],  # D major
        [40, 52, 55, 59],  # E minor
        [48, 55, 60, 63],  # C minor (borrowed iv!)
    ]
    vocal_midis = [71, 74, 71, 72]  # B4, D5, B4, C5

    chunks_l: list[np.ndarray] = []
    chunks_r: list[np.ndarray] = []
    n_bar = int(sr * bar_sec)
    t = np.linspace(0.0, bar_sec, n_bar, endpoint=False)

    for chord, voc_m in zip(chords_midi, vocal_midis, strict=True):
        # Stereo chord pad + bass
        pad = np.zeros(n_bar, dtype=np.float64)
        for idx, m in enumerate(chord):
            amp = 0.28 if idx == 0 else 0.14
            f = _midi_hz(m)
            pad += amp * (np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * 2 * f * t))

        # Beat clicks so beat tracker locks cleanly at 120 BPM
        clicks = np.zeros(n_bar, dtype=np.float64)
        for beat_i in range(4):
            pos = int(beat_i * 0.5 * sr)
            click_len = min(400, n_bar - pos)
            ct = np.arange(click_len) / sr
            clicks[pos : pos + click_len] += 0.35 * np.exp(-ct * 60.0) * np.sin(2 * np.pi * 120.0 * ct)

        # Centered vocal melody with 5.5 Hz ±45-cent vibrato
        f0_hz = _midi_hz(voc_m) * (2.0 ** ((0.45 * np.sin(2 * np.pi * 5.5 * t)) / 12.0))
        phase = 2 * np.pi * np.cumsum(f0_hz) / sr
        env = np.minimum(1.0, t / 0.08) * np.minimum(1.0, (bar_sec - t) / 0.08)
        vocal = 0.45 * env * (np.sin(phase) + 0.4 * np.sin(2 * phase) + 0.2 * np.sin(3 * phase))

        chunks_l.append(pad * 0.65 + clicks + vocal)
        chunks_r.append(pad * 0.55 + clicks + vocal)

    stereo = np.stack([np.concatenate(chunks_l), np.concatenate(chunks_r)], axis=1)
    stereo = stereo / (np.max(np.abs(stereo)) + 1e-8) * 0.85
    sf.write(str(path), stereo.astype(np.float32), sr)


def _synthesize_jazz_chords_wav(path: Path, sr: int = 22050) -> None:
    """Synthesize an 8-second Jazz progression (Cm9 -> F13 -> Bbmaj7 -> B7#11) in Bb major."""
    bar_sec = 2.0
    n_bar = int(sr * bar_sec)
    t = np.linspace(0.0, bar_sec, n_bar, endpoint=False)
    chords = [
        [48, 51, 55, 58, 62],  # Cm9 (C, Eb, G, Bb, D)
        [41, 57, 60, 63, 62],  # F13 (F, A, C, Eb, D)
        [46, 58, 62, 65, 69],  # Bbmaj7 (Bb, D, F, A)
        [47, 59, 63, 65, 69],  # B7#11 (B, D#, F/E#, A)
    ]
    segs = []
    for chord in chords:
        sig = np.zeros(n_bar, dtype=np.float64)
        for idx, m in enumerate(chord):
            amp = 0.35 if idx == 0 else 0.16
            f = _midi_hz(m)
            sig += amp * (np.sin(2 * np.pi * f * t) + 0.25 * np.sin(2 * np.pi * 2 * f * t))
        # Quarter-note jazz walking/ride pulse at 120 BPM
        for beat_i in range(4):
            pos = int(beat_i * 0.5 * sr)
            click_len = min(350, n_bar - pos)
            ct = np.arange(click_len) / sr
            sig[pos : pos + click_len] += 0.28 * np.exp(-ct * 65.0) * np.sin(2 * np.pi * 140.0 * ct)
        segs.append(sig)
    mono = np.concatenate(segs)
    mono = mono / (np.max(np.abs(mono)) + 1e-8) * 0.85
    sf.write(str(path), mono.astype(np.float32), sr)


def test_real_pop_audio_mir_and_vocal_vibrato(tmp_path: Path) -> None:
    wav_path = tmp_path / "pop_vibrato.wav"
    _synthesize_pop_vocal_wav(wav_path)

    profiles = create_default_profile_registry()
    analyzers = create_default_analyzer_registry()
    runner = LocalPythonMIRRunner(stem_backend="lightweight_hpss", transcription_backend="lightweight_f0")

    ir = runner.extract(wav_path, "Pop Vibrato Demo", profiles.get("modern_pop"), tmp_path / "work")
    results = analyzers.run_all(ir, profiles.get("modern_pop"))
    by_id = {r.pass_id: r for r in results}

    assert (tmp_path / "work" / "mir" / "score.musicxml").exists()
    assert (tmp_path / "work" / "mir" / "mir_backends.json").exists()
    assert len(ir.timeline.measures) >= 3
    assert len(ir.harmony) >= 3
    assert len(ir.progressions) >= 1
    assert ir.vocal_analysis.present is True
    assert by_id["vocal_performance"].skipped is False
    assert ir.vocal_analysis.overall_summary is not None
    assert ir.vocal_analysis.overall_summary.pitch_accuracy_score >= 0.7
    assert any(n.jianpu is not None and n.guitar_tab is not None for n in ir.tracks[0].notes)


def test_direct_vocal_vibrato_fft_detection(tmp_path: Path) -> None:
    sr = 22050
    dur = 2.5
    t = np.linspace(0.0, dur, int(sr * dur), endpoint=False)
    # Pure sung A4 (440 Hz) with 5.6 Hz ±50 cent vibrato
    f0 = 440.0 * (2.0 ** ((0.50 * np.sin(2 * np.pi * 5.6 * t)) / 12.0))
    phase = 2 * np.pi * np.cumsum(f0) / sr
    y = 0.7 * (np.sin(phase) + 0.3 * np.sin(2 * phase))
    voc_path = tmp_path / "solo_vocal.wav"
    sf.write(str(voc_path), y.astype(np.float32), sr)

    measures = [MeasureInfo(number=1, start_sec=0.0, end_sec=2.5, key="A major")]
    va = analyze_vocal_stem(voc_path, measures, sr=sr, has_vocals=True)
    assert va.present is True
    assert va.overall_summary is not None
    assert 4.5 <= va.overall_summary.vibrato_avg_rate_hz <= 6.8
    assert any(e.technique == "sustained_vibrato" for e in va.events)


def test_real_jazz_audio_and_symbolic_theory_analyzers(tmp_path: Path) -> None:
    wav_path = tmp_path / "jazz_251.wav"
    _synthesize_jazz_chords_wav(wav_path)

    profiles = create_default_profile_registry()
    analyzers = create_default_analyzer_registry()
    runner = LocalPythonMIRRunner(stem_backend="lightweight_hpss", transcription_backend="lightweight_f0")

    ir_audio = runner.extract(wav_path, "Jazz 251 Audio", profiles.get("jazz"), tmp_path / "jazz_work")
    assert len(ir_audio.harmony) >= 3

    # Verify deep JazzHarmonyPass & ProgressionPatternPass on canonical Cm9 -> F13 -> Bbmaj7 -> B7#11
    jazz_ir = MusicalIR(
        metadata=TrackMetadata(title="Jazz Changes", genre_profile="jazz", global_key=KeyInfo(tonic="Bb", mode="major")),
        timeline=Timeline(
            measures=[
                MeasureInfo(number=i + 1, start_sec=i * 2.0, end_sec=(i + 1) * 2.0, key="Bb major")
                for i in range(4)
            ]
        ),
        harmony=[
            ChordEvent(id="ch_01", measure=1, start_sec=0.0, end_sec=2.0, symbol="Cm9", root="C", quality="min9"),
            ChordEvent(id="ch_02", measure=2, start_sec=2.0, end_sec=4.0, symbol="F13", root="F", quality="dom13"),
            ChordEvent(id="ch_03", measure=3, start_sec=4.0, end_sec=6.0, symbol="Bbmaj7", root="Bb", quality="maj7"),
            ChordEvent(id="ch_04", measure=4, start_sec=6.0, end_sec=8.0, symbol="B7#11", root="B", quality="dom7#11"),
        ],
    )
    analyzers.run_all(jazz_ir, profiles.get("jazz"))

    types = {f.type for f in jazz_ir.theory_findings}
    assert "jazz_ii_v_i" in types
    assert "tritone_substitution" in types
    assert jazz_ir.harmony[0].recommended_scale == "C Dorian"
    assert jazz_ir.harmony[1].recommended_scale == "F Mixolydian"
    assert jazz_ir.harmony[3].recommended_scale == "B Lydian Dominant"
    assert "Tritone Sub" in jazz_ir.progressions[0].label


def test_vocal_critic_factory_modes(tmp_path: Path) -> None:
    s_default = Settings(data_dir=tmp_path, ai_mode="antigravity")
    assert isinstance(create_vocal_critic(s_default), LocalAcousticsVocalCritic)

    s_gemini = Settings(data_dir=tmp_path, ai_mode="gemini", gemini_api_key="test-key")
    assert isinstance(create_vocal_critic(s_gemini), GeminiMultimodalVocalCritic)

    s_vllm = Settings(data_dir=tmp_path, vocal_critic_url="http://gpu-box:8001")
    assert isinstance(create_vocal_critic(s_vllm), VocalCriticVLLMRunner)
