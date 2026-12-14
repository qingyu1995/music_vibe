"""Audio decoding, resampling, and loudness normalization for laptop-safe local MIR."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf


@dataclass
class PreparedAudio:
    source_path: Path
    mono_path: Path
    stereo_path: Path
    sample_rate: int
    duration_sec: float
    rms_db: float
    peak_db: float
    channels: int


def _decode_with_ffmpeg(src: Path, dst_wav: Path, target_sr: int) -> bool:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return False
    cmd = [
        ffmpeg_bin,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(src),
        "-ar",
        str(target_sr),
        "-ac",
        "2",
        "-c:a",
        "pcm_f32le",
        str(dst_wav),
    ]
    res = subprocess.run(cmd, capture_output=True, check=False)
    return res.returncode == 0 and dst_wav.exists()


def prepare_audio(
    audio_path: Path,
    work_dir: Path,
    *,
    analysis_sr: int = 22050,
) -> PreparedAudio:
    """Decode and peak-normalize audio into stereo + analysis-rate mono WAV files."""
    mir_dir = work_dir / "mir"
    mir_dir.mkdir(parents=True, exist_ok=True)
    stereo_path = mir_dir / "normalized_stereo.wav"
    mono_path = mir_dir / "normalized_mono.wav"

    # Try ffmpeg first for broad format support (.mp3, .m4a, .aac, .flac, .wav)
    decoded_via_ffmpeg = False
    if audio_path.suffix.lower() not in {".wav", ".flac"}:
        decoded_via_ffmpeg = _decode_with_ffmpeg(audio_path, stereo_path, analysis_sr)

    if decoded_via_ffmpeg:
        y_stereo, sr = librosa.load(str(stereo_path), sr=analysis_sr, mono=False)
    else:
        try:
            y_stereo, sr = librosa.load(str(audio_path), sr=analysis_sr, mono=False)
        except Exception as exc:
            if not _decode_with_ffmpeg(audio_path, stereo_path, analysis_sr):
                raise RuntimeError(
                    f"Could not decode audio file '{audio_path.name}'. "
                    "Ensure the file is valid WAV/FLAC or install ffmpeg for MP3/M4A decoding."
                ) from exc
            y_stereo, sr = librosa.load(str(stereo_path), sr=analysis_sr, mono=False)

    y_arr = np.asarray(y_stereo, dtype=np.float32)
    if y_arr.ndim == 1:
        channels = 1
        y_mono = y_arr
        y_out_stereo = np.stack([y_mono, y_mono], axis=0)
    else:
        channels = int(y_arr.shape[0])
        y_mono = np.mean(y_arr, axis=0)
        y_out_stereo = y_arr[:2] if channels >= 2 else np.stack([y_mono, y_mono], axis=0)

    duration_sec = round(float(len(y_mono)) / float(sr), 3) if sr > 0 else 0.0
    peak = float(np.max(np.abs(y_mono))) if y_mono.size > 0 else 0.0
    rms = float(np.sqrt(np.mean(y_mono**2))) if y_mono.size > 0 else 0.0

    # Safe peak normalization to -1 dBFS when signal is non-silent
    if peak > 1e-6:
        target_peak = 10.0 ** (-1.0 / 20.0)
        gain = target_peak / peak
        y_mono = np.clip(y_mono * gain, -1.0, 1.0)
        y_out_stereo = np.clip(y_out_stereo * gain, -1.0, 1.0)
        peak = float(np.max(np.abs(y_mono)))
        rms = float(np.sqrt(np.mean(y_mono**2)))

    rms_db = round(20.0 * float(np.log10(max(rms, 1e-7))), 2)
    peak_db = round(20.0 * float(np.log10(max(peak, 1e-7))), 2)

    sf.write(str(mono_path), y_mono, sr, subtype="PCM_16")
    sf.write(str(stereo_path), y_out_stereo.T, sr, subtype="PCM_16")

    return PreparedAudio(
        source_path=audio_path,
        mono_path=mono_path,
        stereo_path=stereo_path,
        sample_rate=sr,
        duration_sec=duration_sec,
        rms_db=rms_db,
        peak_db=peak_db,
        channels=channels,
    )
