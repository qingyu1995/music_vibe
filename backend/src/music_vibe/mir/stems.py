"""Pluggable sequential stem separation (Demucs subprocess + lightweight laptop HPSS fallback)."""

from __future__ import annotations

import gc
import importlib.util
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import librosa
import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfiltfilt

from music_vibe.mir.audio_prep import PreparedAudio
from music_vibe.profiles.base import GenreProfile


@dataclass
class StemBundle:
    backend_used: str
    vocals_path: Path
    harmony_path: Path
    bass_path: Path
    drums_path: Path
    has_vocals: bool
    vocal_presence_score: float
    has_guitar: bool = False
    # All separated stems retained by role (e.g. vocals/drums/bass/guitar/piano/other for htdemucs_6s)
    stem_paths: dict[str, Path] = field(default_factory=dict)


def _butter_filter(
    y: np.ndarray,
    sr: int,
    *,
    low_hz: float | None = None,
    high_hz: float | None = None,
    order: int = 4,
) -> np.ndarray:
    if y.size < 32:
        return y.copy()
    nyq = 0.5 * sr
    if low_hz is not None and high_hz is not None:
        wn = [max(low_hz / nyq, 1e-4), min(high_hz / nyq, 0.999)]
        sos = butter(order, wn, btype="bandpass", output="sos")
    elif low_hz is not None:
        sos = butter(order, max(low_hz / nyq, 1e-4), btype="highpass", output="sos")
    elif high_hz is not None:
        sos = butter(order, min(high_hz / nyq, 0.999), btype="lowpass", output="sos")
    else:
        return y.copy()
    return sosfiltfilt(sos, y).astype(np.float32)


def _estimate_vocal_presence(y_vocals: np.ndarray, y_full: np.ndarray, sr: int) -> tuple[bool, float]:
    """Estimate whether active singing voice is present in the vocal stem."""
    if y_vocals.size < sr // 2:
        return False, 0.0

    full_rms = float(np.sqrt(np.mean(y_full**2))) + 1e-8
    voc_rms = float(np.sqrt(np.mean(y_vocals**2)))
    if voc_rms < 1e-4:
        return False, 0.0

    energy_ratio = min(1.0, voc_rms / full_rms)
    # Check pitch-band spectral tonality (vocals have strong harmonic energy in 180-2200 Hz)
    flatness = librosa.feature.spectral_flatness(y=y_vocals)
    tonality = float(np.clip(1.0 - np.median(flatness) * 4.0, 0.0, 1.0))

    # Measure active frames above -35 dB relative to peak
    frame_rms = librosa.feature.rms(y=y_vocals, frame_length=2048, hop_length=512)[0]
    active_ratio = float(np.mean(frame_rms > (np.max(frame_rms) * 0.12 + 1e-5)))

    # Check if fundamental energy actually exists in vocal range (not pure low bass)
    stft_mag = np.abs(librosa.stft(y_vocals, n_fft=2048, hop_length=512))
    freqs = librosa.fft_frequencies(sr=sr, n_fft=2048)
    vocal_band = (freqs >= 220.0) & (freqs <= 2400.0)
    band_share = float(np.sum(stft_mag[vocal_band]) / (np.sum(stft_mag) + 1e-8))

    score = round(float(np.clip(0.35 * energy_ratio + 0.25 * tonality + 0.2 * active_ratio + 0.2 * band_share, 0.0, 1.0)), 3)
    return (score >= 0.42 and band_share >= 0.35), score


def is_demucs_available() -> bool:
    return importlib.util.find_spec("demucs") is not None or shutil.which("demucs") is not None


class DemucsStemRunner:
    """Runs local Demucs (`htdemucs`) in an isolated subprocess so VRAM/RAM exits cleanly."""

    name = "demucs_htdemucs"

    def separate(self, prepared: PreparedAudio, stems_dir: Path, profile: GenreProfile) -> StemBundle:
        stems_dir.mkdir(parents=True, exist_ok=True)
        model = "htdemucs_6s" if "guitar" in profile.stem_roles else "htdemucs"
        cmd = [
            sys.executable,
            "-m",
            "demucs",
            "-n",
            model,
            "-o",
            str(stems_dir),
            str(prepared.stereo_path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode != 0:
            raise RuntimeError(f"Demucs failed ({res.returncode}): {res.stderr[:400]}")

        track_dir = stems_dir / model / prepared.stereo_path.stem
        vocals_path = track_dir / "vocals.wav"
        bass_path = track_dir / "bass.wav"
        drums_path = track_dir / "drums.wav"
        other_path = track_dir / "other.wav"
        guitar_path = track_dir / "guitar.wav"
        piano_path = track_dir / "piano.wav"

        y_voc, sr = librosa.load(str(vocals_path), sr=prepared.sample_rate, mono=True)
        y_full, _ = librosa.load(str(prepared.mono_path), sr=prepared.sample_rate, mono=True)
        has_vocals, vocal_score = _estimate_vocal_presence(y_voc, y_full, sr)

        has_guitar = False
        if guitar_path.exists():
            y_gtr, _ = librosa.load(str(guitar_path), sr=prepared.sample_rate, mono=True)
            has_guitar = float(np.sqrt(np.mean(y_gtr**2))) > 0.02

        stem_paths: dict[str, Path] = {}
        for role_key, path in (
            ("vocals", vocals_path),
            ("drums", drums_path),
            ("bass", bass_path),
            ("guitar", guitar_path),
            ("piano", piano_path),
            ("other", other_path),
        ):
            if path.exists():
                stem_paths[role_key] = path

        gc.collect()
        return StemBundle(
            backend_used=f"demucs:{model}",
            vocals_path=vocals_path,
            harmony_path=other_path if other_path.exists() else prepared.mono_path,
            bass_path=bass_path if bass_path.exists() else prepared.mono_path,
            drums_path=drums_path if drums_path.exists() else prepared.mono_path,
            has_vocals=has_vocals,
            vocal_presence_score=vocal_score,
            has_guitar=has_guitar,
            stem_paths=stem_paths,
        )


class LightweightHPSSStemRunner:
    """Fast laptop-CPU stem splitter using HPSS + Mid/Side + Butterworth frequency bands."""

    name = "lightweight_hpss"

    def separate(self, prepared: PreparedAudio, stems_dir: Path, profile: GenreProfile) -> StemBundle:
        stems_dir.mkdir(parents=True, exist_ok=True)
        sr = prepared.sample_rate
        y_stereo, _ = librosa.load(str(prepared.stereo_path), sr=sr, mono=False)
        y_mono, _ = librosa.load(str(prepared.mono_path), sr=sr, mono=True)

        # Harmonic / Percussive separation
        if y_mono.size >= 2048:
            y_harm, y_perc = librosa.effects.hpss(y_mono)
        else:
            y_harm, y_perc = y_mono.copy(), np.zeros_like(y_mono)

        # Mid-channel emphasis for centered vocals when stereo has genuine width
        if y_stereo.ndim == 2 and y_stereo.shape[0] >= 2:
            mid = 0.5 * (y_stereo[0] + y_stereo[1])
            side = 0.5 * (y_stereo[0] - y_stereo[1])
            side_energy = float(np.sqrt(np.mean(side**2)))
            vocal_source = mid - 0.5 * np.abs(side) if side_energy > 0.01 else y_harm
        else:
            vocal_source = y_harm

        y_bass = _butter_filter(y_harm, sr, high_hz=220.0)
        y_vocals = _butter_filter(vocal_source, sr, low_hz=180.0, high_hz=3800.0)
        y_harmony = _butter_filter(y_harm, sr, low_hz=80.0, high_hz=5000.0)

        vocals_path = stems_dir / "vocals.wav"
        harmony_path = stems_dir / "harmony.wav"
        bass_path = stems_dir / "bass.wav"
        drums_path = stems_dir / "drums.wav"

        sf.write(str(vocals_path), y_vocals, sr, subtype="PCM_16")
        sf.write(str(harmony_path), y_harmony, sr, subtype="PCM_16")
        sf.write(str(bass_path), y_bass, sr, subtype="PCM_16")
        sf.write(str(drums_path), y_perc, sr, subtype="PCM_16")

        has_vocals, vocal_score = _estimate_vocal_presence(y_vocals, y_mono, sr)
        # If profile explicitly disables vocals, mark absent
        if profile.vocal_analysis_mode == "off":
            has_vocals = False

        # Mid-high harmonic strumming/comping heuristic for guitar presence
        y_mid_harm = _butter_filter(y_harm, sr, low_hz=160.0, high_hz=2600.0)
        has_guitar = float(np.sqrt(np.mean(y_mid_harm**2))) > 0.04 and "guitar" in profile.stem_roles

        gc.collect()
        return StemBundle(
            backend_used=self.name,
            vocals_path=vocals_path,
            harmony_path=harmony_path,
            bass_path=bass_path,
            drums_path=drums_path,
            has_vocals=has_vocals,
            vocal_presence_score=vocal_score,
            has_guitar=has_guitar,
            stem_paths={
                "vocals": vocals_path,
                "harmony": harmony_path,
                "bass": bass_path,
                "drums": drums_path,
            },
        )


def run_stem_separation(
    prepared: PreparedAudio,
    work_dir: Path,
    profile: GenreProfile,
    *,
    backend: Literal["auto", "demucs", "lightweight_hpss"] = "auto",
) -> StemBundle:
    stems_dir = work_dir / "mir" / "stems"
    if backend == "demucs" or (backend == "auto" and is_demucs_available()):
        try:
            return DemucsStemRunner().separate(prepared, stems_dir, profile)
        except RuntimeError:
            if backend == "demucs":
                raise
    return LightweightHPSSStemRunner().separate(prepared, stems_dir, profile)
