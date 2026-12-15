"""Local laptop-lightweight A/B audio synthesizer for Draft Q&A comparisons.

Supports FluidSynth + SoundFont when installed on the user's laptop, and falls back
automatically to a fast, zero-dependency NumPy/SciPy warm electric-piano harmonic
synthesizer so A/B audio comparisons always work out of the box.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

from music_vibe.storyboard.schema import QAComparisonSegment
from music_vibe.synth.voicings import parse_chord_symbol
from music_vibe.theory.ir import MusicalIR, NoteEvent

DEFAULT_SOUNDFONT_CANDIDATES: tuple[Path, ...] = (
    Path("/usr/share/sounds/sf2/MuseScore_General.sf2"),
    Path("/usr/share/sounds/sf2/FluidR3_GM.sf2"),
    Path("/usr/share/soundfonts/FluidR3_GM.sf2"),
    Path("/usr/local/share/soundfonts/default.sf2"),
    Path("/opt/homebrew/share/soundfonts/default.sf2"),
)


def find_fluidsynth_and_soundfont() -> tuple[str | None, Path | None]:
    """Detect whether FluidSynth and a GM SoundFont are installed locally."""
    binary = shutil.which("fluidsynth")
    env_sf = os.environ.get("MUSIC_VIBE_SOUNDFONT_PATH")
    candidates = [Path(env_sf)] if env_sf else []
    candidates.extend(DEFAULT_SOUNDFONT_CANDIDATES)
    sf_path = next((p for p in candidates if p.exists()), None)
    return binary, sf_path


def _midi_to_hz(midi: int) -> float:
    return 440.0 * (2.0 ** ((midi - 69) / 12.0))


def _render_epiano_note(
    midi: int,
    duration_sec: float,
    sr: int,
    velocity: float = 0.7,
    is_melody: bool = False,
) -> np.ndarray:
    """Synthesize a warm Rhodes/acoustic-piano-like stereo note via additive harmonics."""
    total_dur = duration_sec + 0.35
    n_samples = max(1, int(total_dur * sr))
    t = np.arange(n_samples, dtype=np.float64) / sr
    freq = _midi_to_hz(midi)

    # Harmonics: warm fundamental + gentle 2nd/3rd + subtle tine shimmer on attack
    attack_sec = 0.008 if is_melody else 0.015
    env_attack = np.minimum(1.0, t / max(attack_sec, 1e-4))
    decay_rate = 1.6 if is_melody else 1.25
    env_decay = np.exp(-decay_rate * t)
    release_start = duration_sec
    release_mask = t > release_start
    env_release = np.ones_like(t)
    env_release[release_mask] = np.exp(-9.0 * (t[release_mask] - release_start))
    env = env_attack * env_decay * env_release

    # Fast decaying tine/bell partial for realistic keyboard clarity
    tine_env = env_attack * np.exp(-14.0 * t)
    sig_l = (
        0.65 * np.sin(2.0 * np.pi * freq * t)
        + 0.22 * np.sin(2.0 * np.pi * (2.0 * freq) * t + 0.15)
        + 0.09 * np.sin(2.0 * np.pi * (3.0 * freq) * t)
        + 0.06 * tine_env * np.sin(2.0 * np.pi * (4.0 * freq) * t)
    )
    # Slight stereo detune/chorus width
    detune = 1.0012 if not is_melody else 1.0005
    sig_r = (
        0.65 * np.sin(2.0 * np.pi * (freq * detune) * t + 0.2)
        + 0.22 * np.sin(2.0 * np.pi * (2.0 * freq * detune) * t + 0.35)
        + 0.09 * np.sin(2.0 * np.pi * (3.0 * freq) * t + 0.1)
        + 0.06 * tine_env * np.sin(2.0 * np.pi * (4.0 * freq) * t)
    )

    stereo = np.stack([sig_l * env, sig_r * env], axis=1) * velocity
    return stereo


def _render_via_fluidsynth(
    voicing_sequence: list[tuple[float, float, list[int]]],
    melody_notes: list[tuple[float, float, int]],
    bpm: float,
    output_wav: Path,
    *,
    fluidsynth_bin: str,
    soundfont: Path,
    sr: int = 44100,
) -> bool:
    """Render MIDI events via FluidSynth if available; returns True on success."""
    try:
        from music21 import chord as m21_chord
        from music21 import instrument, note, stream, tempo
    except ImportError:
        return False

    score = stream.Score()
    chord_part = stream.Part()
    chord_part.insert(0.0, instrument.ElectricPiano())
    chord_part.insert(0.0, tempo.MetronomeMark(number=bpm))

    sec_per_beat = 60.0 / max(bpm, 40.0)
    for start_sec, dur_sec, midis in voicing_sequence:
        ch = m21_chord.Chord(midis)
        ch.quarterLength = max(0.5, round(dur_sec / sec_per_beat, 2))
        chord_part.insert(round(start_sec / sec_per_beat, 2), ch)
    score.insert(0.0, chord_part)

    if melody_notes:
        mel_part = stream.Part()
        mel_part.insert(0.0, instrument.Piano())
        for start_sec, dur_sec, midi in melody_notes:
            n = note.Note(midi)
            n.quarterLength = max(0.25, round(dur_sec / sec_per_beat, 2))
            mel_part.insert(round(start_sec / sec_per_beat, 2), n)
        score.insert(0.0, mel_part)

    with tempfile.NamedTemporaryFile(suffix=".mid", delete=False) as tmp:
        midi_path = Path(tmp.name)
    try:
        score.write("midi", fp=str(midi_path))
        cmd = [
            fluidsynth_bin,
            "-ni",
            "-F",
            str(output_wav),
            "-r",
            str(sr),
            str(soundfont),
            str(midi_path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=20, check=False)
        return res.returncode == 0 and output_wav.exists() and output_wav.stat().st_size > 100
    except (OSError, subprocess.SubprocessError):
        return False
    finally:
        midi_path.unlink(missing_ok=True)


def synthesize_chord_comparison_clip(
    chord_symbol: str,
    *,
    next_chord_symbol: str | None = None,
    melody_notes: list[NoteEvent] | None = None,
    anchor_start_sec: float = 0.0,
    bpm: float = 116.0,
    swing_ratio: float = 0.5,
    output_wav: Path,
    sr: int = 44100,
) -> tuple[Path, str, list[str]]:
    """Synthesize a crisp 2-bar (approx 3.5–4.5 s) musical A or B comparison WAV clip.

    Returns `(output_wav, engine_used, resolved_pitch_classes)`.
    """
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    _, pcs, main_voicing = parse_chord_symbol(chord_symbol)
    _, _, next_voicing = parse_chord_symbol(next_chord_symbol) if next_chord_symbol else ("", [], main_voicing)

    beat_sec = 60.0 / max(min(bpm, 200.0), 55.0)
    bar_sec = beat_sec * 4.0
    total_sec = min(max(bar_sec * 2.0, 2.8), 5.2)
    bar_sec = total_sec / 2.0
    beat_sec = bar_sec / 4.0

    # Rhythmic comping: Pop uses steady beat 1 + syncopated beat 2.5; Jazz uses swing push
    comp_offset = beat_sec * (2.66 if swing_ratio > 0.55 else 2.5)
    voicing_sequence: list[tuple[float, float, list[int]]] = [
        (0.05, comp_offset - 0.1, main_voicing),
        (comp_offset, bar_sec - comp_offset - 0.05, main_voicing),
        (bar_sec, bar_sec - 0.15, next_voicing),
    ]

    mel_events: list[tuple[float, float, int]] = []
    if melody_notes:
        for n in melody_notes:
            rel_start = n.start_sec - anchor_start_sec
            if -0.05 <= rel_start < total_sec - 0.15:
                s = max(0.05, rel_start)
                d = min(max(0.18, n.end_sec - n.start_sec), total_sec - s)
                mel_events.append((s, d, int(n.midi)))

    # Try FluidSynth first when available on the user's machine
    fs_bin, sf_path = find_fluidsynth_and_soundfont()
    if fs_bin and sf_path:
        ok = _render_via_fluidsynth(
            voicing_sequence,
            mel_events,
            bpm,
            output_wav,
            fluidsynth_bin=fs_bin,
            soundfont=sf_path,
            sr=sr,
        )
        if ok:
            return output_wav, "fluidsynth", pcs

    # Zero-dependency built-in warm electric-piano synthesizer fallback
    total_samples = int((total_sec + 0.45) * sr)
    mix = np.zeros((total_samples, 2), dtype=np.float64)

    for start_s, dur_s, midis in voicing_sequence:
        start_idx = int(start_s * sr)
        for v_idx, midi in enumerate(midis):
            # Subtle upward arpeggio strum (12 ms per note) for organic warmth
            strum_idx = start_idx + int(v_idx * 0.012 * sr)
            vel = 0.24 if v_idx == 0 else 0.17
            tone = _render_epiano_note(midi, dur_s, sr, velocity=vel, is_melody=False)
            end_idx = min(total_samples, strum_idx + tone.shape[0])
            if end_idx > strum_idx:
                mix[strum_idx:end_idx] += tone[: end_idx - strum_idx]

    for start_s, dur_s, midi in mel_events:
        start_idx = int(start_s * sr)
        tone = _render_epiano_note(midi, dur_s, sr, velocity=0.32, is_melody=True)
        end_idx = min(total_samples, start_idx + tone.shape[0])
        if end_idx > start_idx:
            mix[start_idx:end_idx] += tone[: end_idx - start_idx]

    # Gentle soft-clip and normalize to -1.5 dBFS
    peak = float(np.max(np.abs(mix))) if mix.size else 1.0
    if peak > 1e-6:
        mix = np.tanh((mix / peak) * 1.15) * 0.84

    sf.write(str(output_wav), mix.astype(np.float32), sr, subtype="PCM_16")
    return output_wav, "builtin_epiano", pcs


def synthesize_qa_comparison_audio(
    ir: MusicalIR,
    qa: QAComparisonSegment,
    qa_audio_dir: Path,
) -> QAComparisonSegment:
    """Populate synthesized A & B audio clips and verified pitch classes on a Q&A insert."""
    qa_audio_dir.mkdir(parents=True, exist_ok=True)

    # Locate next chord for natural harmonic resolution in Bar 2 of each example
    chord_idx = next(
        (idx for idx, c in enumerate(ir.harmony) if c.measure == qa.anchor_measure),
        0,
    )
    next_chord_sym: str | None = None
    if ir.harmony:
        # Skip barline continuations / repeated symbols so bar 2 is a real change.
        anchor_symbol = ir.harmony[chord_idx].symbol
        next_chord_sym = next(
            (c.symbol for c in ir.harmony[chord_idx + 1 :] if c.symbol != anchor_symbol),
            None,
        )

    anchor_chord = ir.harmony[chord_idx] if ir.harmony else None
    anchor_start = anchor_chord.start_sec if anchor_chord else qa.trigger_sec

    # Extract lead melody notes around the anchor measure for realistic A/B context
    lead_track = next(
        (t for t in ir.tracks if t.role in {"lead_vocal", "lead_melody"}),
        ir.tracks[0] if ir.tracks else None,
    )
    context_melody: list[NoteEvent] = []
    if lead_track:
        context_melody = [
            n
            for n in lead_track.notes
            if qa.anchor_measure <= n.measure <= qa.anchor_measure + 1
        ]

    wav_a = qa_audio_dir / f"{qa.id}_a.wav"
    wav_b = qa_audio_dir / f"{qa.id}_b.wav"

    _, _, orig_pcs = synthesize_chord_comparison_clip(
        qa.original.chord_symbol,
        next_chord_symbol=next_chord_sym,
        melody_notes=context_melody,
        anchor_start_sec=anchor_start,
        bpm=ir.metadata.bpm_global,
        swing_ratio=ir.metadata.feel.swing_ratio,
        output_wav=wav_a,
    )
    _, _, alt_pcs = synthesize_chord_comparison_clip(
        qa.alternative.chord_symbol,
        next_chord_symbol=next_chord_sym,
        melody_notes=context_melody,
        anchor_start_sec=anchor_start,
        bpm=ir.metadata.bpm_global,
        swing_ratio=ir.metadata.feel.swing_ratio,
        output_wav=wav_b,
    )

    if not qa.original.pitch_classes:
        qa.original.pitch_classes = orig_pcs
    if not qa.alternative.pitch_classes:
        qa.alternative.pitch_classes = alt_pcs
    qa.original.audio_clip_path = f"qa_audio/{wav_a.name}"
    qa.alternative.audio_clip_path = f"qa_audio/{wav_b.name}"
    return qa
