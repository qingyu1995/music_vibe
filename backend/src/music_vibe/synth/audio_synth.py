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
from music_vibe.synth.voicings import (
    build_styled_voicing,
    build_walking_bass_line,
    parse_chord_symbol,
)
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


def _render_bass_note(
    midi: int,
    duration_sec: float,
    sr: int,
    velocity: float = 0.42,
) -> np.ndarray:
    """Synthesize a warm, focused electric/upright bass stereo note centered in the low end."""
    total_dur = duration_sec + 0.22
    n_samples = max(1, int(total_dur * sr))
    t = np.arange(n_samples, dtype=np.float64) / sr
    freq = _midi_to_hz(midi)

    env_attack = np.minimum(1.0, t / 0.012)
    env_decay = np.exp(-1.1 * t)
    release_mask = t > duration_sec
    env_release = np.ones_like(t)
    env_release[release_mask] = np.exp(-11.0 * (t[release_mask] - duration_sec))
    pluck = np.exp(-18.0 * t)
    env = env_attack * env_decay * env_release

    sig = (
        0.74 * np.sin(2.0 * np.pi * freq * t)
        + 0.20 * np.sin(2.0 * np.pi * (2.0 * freq) * t)
        + 0.06 * pluck * np.sin(2.0 * np.pi * (3.0 * freq) * t)
    ) * env * velocity
    return np.stack([sig, sig], axis=1)


def _render_via_fluidsynth(
    voicing_sequence: list[tuple[float, float, list[int]]],
    melody_notes: list[tuple[float, float, int]],
    bpm: float,
    output_wav: Path,
    *,
    fluidsynth_bin: str,
    soundfont: Path,
    sr: int = 44100,
    bass_notes: list[tuple[float, float, int]] | None = None,
) -> bool:
    """Render MIDI events via FluidSynth if available; returns True on success."""
    try:
        from music21 import chord as m21_chord
        from music21 import instrument, note, stream, tempo
    except ImportError:
        return False

    score = stream.Score()
    sec_per_beat = 60.0 / max(bpm, 40.0)

    if voicing_sequence:
        chord_part = stream.Part()
        chord_part.insert(0.0, instrument.ElectricPiano())
        chord_part.insert(0.0, tempo.MetronomeMark(number=bpm))
        for start_sec, dur_sec, midis in voicing_sequence:
            if not midis:
                continue
            ch = m21_chord.Chord(midis)
            ch.quarterLength = max(0.25, round(dur_sec / sec_per_beat, 2))
            chord_part.insert(round(start_sec / sec_per_beat, 2), ch)
        score.insert(0.0, chord_part)

    if bass_notes:
        bass_part = stream.Part()
        bass_part.insert(0.0, instrument.ElectricBass())
        for start_sec, dur_sec, midi in bass_notes:
            n = note.Note(midi)
            n.quarterLength = max(0.25, round(dur_sec / sec_per_beat, 2))
            bass_part.insert(round(start_sec / sec_per_beat, 2), n)
        score.insert(0.0, bass_part)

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


def _build_comping_events(
    bar_start: float,
    bar_sec: float,
    beat_sec: float,
    midis: list[int],
    *,
    rhythm_style: str,
    swing_ratio: float,
) -> list[tuple[float, float, list[int]]]:
    """Generate rhythmic chord hits inside one bar according to `rhythm_style`."""
    if not midis:
        return []
    style = (rhythm_style or "default").strip().lower()
    if style == "sustained_pad":
        return [(bar_start, bar_sec - 0.08, midis)]
    if style == "arpeggio_8th":
        events: list[tuple[float, float, list[int]]] = []
        step = beat_sec / 2.0
        for idx in range(8):
            m = midis[idx % len(midis)]
            events.append((bar_start + idx * step, step * 1.35, [m]))
        return events
    if style == "bossa":
        return [
            (bar_start, beat_sec * 1.35, midis),
            (bar_start + beat_sec * 1.5, beat_sec * 0.9, midis),
            (bar_start + beat_sec * 3.0, beat_sec * 0.85, midis),
        ]
    if style == "staccato_chop":
        return [
            (bar_start + beat_sec * 0.5, beat_sec * 0.35, midis),
            (bar_start + beat_sec * 1.5, beat_sec * 0.35, midis),
            (bar_start + beat_sec * 2.5, beat_sec * 0.35, midis),
            (bar_start + beat_sec * 3.5, beat_sec * 0.35, midis),
        ]
    if style == "jazz_swing" or (style == "default" and swing_ratio > 0.55):
        push = beat_sec * 2.66
        return [
            (bar_start, beat_sec * 1.6, midis),
            (bar_start + push, beat_sec * 0.9, midis),
        ]
    # default / pop_syncopated
    comp_offset = beat_sec * 2.5
    return [
        (bar_start, comp_offset - 0.1, midis),
        (bar_start + comp_offset, bar_sec - comp_offset - 0.05, midis),
    ]


def _build_bass_events(
    bar_start: float,
    bar_sec: float,
    beat_sec: float,
    bass_midi: int,
    next_bass_midi: int,
    *,
    bass_pattern: str,
) -> list[tuple[float, float, int]]:
    """Generate rhythmic bass events inside one bar according to `bass_pattern`."""
    pat = (bass_pattern or "default").strip().lower()
    if pat == "none":
        return []
    if pat in {"whole_note", "pedal"}:
        return [(bar_start, bar_sec - 0.06, bass_midi)]
    if pat == "half_note":
        fifth = bass_midi + 7 if bass_midi + 7 <= 57 else bass_midi - 5
        return [
            (bar_start, beat_sec * 1.9, bass_midi),
            (bar_start + beat_sec * 2.0, beat_sec * 1.85, fifth),
        ]
    if pat == "walking":
        line = build_walking_bass_line(bass_midi, next_bass_midi, beats=4)
        return [(bar_start + i * beat_sec, beat_sec * 0.92, m) for i, m in enumerate(line)]
    if pat == "octave_pulse":
        step = beat_sec / 2.0
        return [
            (bar_start + i * step, step * 0.85, bass_midi + (12 if i % 2 == 1 else 0))
            for i in range(8)
        ]
    if pat == "syncopated":
        return [
            (bar_start, beat_sec * 1.35, bass_midi),
            (bar_start + beat_sec * 1.5, beat_sec * 0.9, bass_midi),
            (bar_start + beat_sec * 2.5, beat_sec * 1.25, bass_midi + 7 if bass_midi + 7 <= 57 else bass_midi),
        ]
    # default: warm anchor on beat 1 + gentle pickup pulse
    return [(bar_start, bar_sec - 0.1, bass_midi)]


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
    voicing_style: str = "default",
    bass_pattern: str = "default",
    rhythm_style: str = "default",
    arrangement_mode: str = "default",
    pedal_bass: str | None = None,
) -> tuple[Path, str, list[str]]:
    """Synthesize a crisp 2-bar (approx 3.5–4.5 s) musical A or B comparison WAV clip.

    Supports chord swaps as well as voicing, bass-line, comping-rhythm, pedal-bass,
    and re-orchestration/register what-if variations.

    Returns `(output_wav, engine_used, resolved_pitch_classes)`.
    """
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    _, pcs, main_bass, main_upper = build_styled_voicing(
        chord_symbol, voicing_style=voicing_style, pedal_bass=pedal_bass
    )
    if next_chord_symbol:
        _, _, next_bass, next_upper = build_styled_voicing(
            next_chord_symbol, voicing_style=voicing_style, pedal_bass=pedal_bass
        )
    else:
        next_bass, next_upper = main_bass, list(main_upper)

    arr_mode = (arrangement_mode or "default").strip().lower()
    if arr_mode == "octave_up":
        main_upper = [min(96, m + 12) for m in main_upper]
        next_upper = [min(96, m + 12) for m in next_upper]
    elif arr_mode == "octave_down":
        main_upper = [max(40, m - 12) for m in main_upper]
        next_upper = [max(40, m - 12) for m in next_upper]

    include_chords = arr_mode != "bass_and_melody"
    include_bass = arr_mode != "chords_only" and (bass_pattern or "default").lower() != "none"
    include_melody = arr_mode not in {"no_melody", "chords_only"}

    beat_sec = 60.0 / max(min(bpm, 200.0), 55.0)
    bar_sec = beat_sec * 4.0
    total_sec = min(max(bar_sec * 2.0, 2.8), 5.2)
    bar_sec = total_sec / 2.0
    beat_sec = bar_sec / 4.0

    effective_rhythm = rhythm_style
    if (voicing_style or "").lower() == "arpeggio" and (rhythm_style or "default").lower() == "default":
        effective_rhythm = "arpeggio_8th"

    voicing_sequence: list[tuple[float, float, list[int]]] = []
    if include_chords:
        voicing_sequence.extend(
            _build_comping_events(
                0.05,
                bar_sec - 0.05,
                beat_sec,
                main_upper,
                rhythm_style=effective_rhythm,
                swing_ratio=swing_ratio,
            )
        )
        voicing_sequence.extend(
            _build_comping_events(
                bar_sec,
                bar_sec - 0.05,
                beat_sec,
                next_upper,
                rhythm_style=effective_rhythm,
                swing_ratio=swing_ratio,
            )
        )

    bass_events: list[tuple[float, float, int]] = []
    if include_bass:
        eff_bass_pat = "pedal" if (pedal_bass and (bass_pattern or "default") == "default") else bass_pattern
        bass_events.extend(
            _build_bass_events(0.05, bar_sec - 0.05, beat_sec, main_bass, next_bass, bass_pattern=eff_bass_pat)
        )
        bass_events.extend(
            _build_bass_events(bar_sec, bar_sec - 0.05, beat_sec, next_bass, main_bass, bass_pattern=eff_bass_pat)
        )

    mel_events: list[tuple[float, float, int]] = []
    if include_melody and melody_notes:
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
            bass_notes=bass_events,
        )
        if ok:
            return output_wav, "fluidsynth", pcs

    # Zero-dependency built-in warm electric-piano + bass synthesizer fallback
    total_samples = int((total_sec + 0.45) * sr)
    mix = np.zeros((total_samples, 2), dtype=np.float64)

    for start_s, dur_s, midis in voicing_sequence:
        start_idx = int(start_s * sr)
        strum_step = 0.0 if len(midis) <= 1 else 0.012
        for v_idx, midi in enumerate(midis):
            strum_idx = start_idx + int(v_idx * strum_step * sr)
            vel = 0.21 if v_idx == 0 else 0.17
            tone = _render_epiano_note(midi, dur_s, sr, velocity=vel, is_melody=False)
            end_idx = min(total_samples, strum_idx + tone.shape[0])
            if end_idx > strum_idx:
                mix[strum_idx:end_idx] += tone[: end_idx - strum_idx]

    for start_s, dur_s, midi in bass_events:
        start_idx = int(start_s * sr)
        tone = _render_bass_note(midi, dur_s, sr, velocity=0.38)
        end_idx = min(total_samples, start_idx + tone.shape[0])
        if end_idx > start_idx:
            mix[start_idx:end_idx] += tone[: end_idx - start_idx]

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
        (t for t in ir.tracks if t.role in {"vocal", "melody", "lead_vocal", "lead_melody"}),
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
        voicing_style=qa.original.voicing_style,
        bass_pattern=qa.original.bass_pattern,
        rhythm_style=qa.original.rhythm_style,
        arrangement_mode=qa.original.arrangement_mode,
        pedal_bass=qa.original.pedal_bass,
    )
    _, _, alt_pcs = synthesize_chord_comparison_clip(
        qa.alternative.chord_symbol,
        next_chord_symbol=next_chord_sym,
        melody_notes=context_melody,
        anchor_start_sec=anchor_start,
        bpm=ir.metadata.bpm_global,
        swing_ratio=ir.metadata.feel.swing_ratio,
        output_wav=wav_b,
        voicing_style=qa.alternative.voicing_style,
        bass_pattern=qa.alternative.bass_pattern,
        rhythm_style=qa.alternative.rhythm_style,
        arrangement_mode=qa.alternative.arrangement_mode,
        pedal_bass=qa.alternative.pedal_bass,
    )

    if not qa.original.pitch_classes:
        qa.original.pitch_classes = orig_pcs
    if not qa.alternative.pitch_classes:
        qa.alternative.pitch_classes = alt_pcs
    qa.original.audio_clip_path = f"qa_audio/{wav_a.name}"
    qa.alternative.audio_clip_path = f"qa_audio/{wav_b.name}"
    return qa


def synthesize_ir_excerpt(
    ir: MusicalIR,
    start_measure: int,
    end_measure: int,
    output_wav: Path,
    *,
    track_role: str | None = None,
    sr: int = 22050,
) -> tuple[Path, float, float]:
    """Synthesize a bar-range WAV excerpt directly from symbolic IR tracks & harmony.

    Used by `export_audio_excerpt` when a project is symbolic-only (no source audio file).
    Returns `(output_wav, start_sec, end_sec)`.
    """
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    m_map = {m.number: m for m in ir.timeline.measures}
    bpb = max(ir.timeline.beats_per_bar, 1)
    bar_sec = (60.0 / max(ir.metadata.bpm_global, 40.0)) * bpb
    start_sec = m_map[start_measure].start_sec if start_measure in m_map else max(0.0, (start_measure - 1) * bar_sec)
    end_sec = m_map[end_measure].end_sec if end_measure in m_map else start_sec + max(1, end_measure - start_measure + 1) * bar_sec
    dur_sec = max(0.5, min(end_sec - start_sec, 60.0))
    end_sec = start_sec + dur_sec

    total_samples = int((dur_sec + 0.35) * sr)
    mix = np.zeros((total_samples, 2), dtype=np.float64)

    role_filter = (track_role or "").strip().lower()
    rendered_any_notes = False
    for tr in ir.tracks:
        if tr.role == "drums":
            continue
        if role_filter and role_filter != "mix" and tr.role.lower() != role_filter:
            continue
        is_bass = tr.role == "bass"
        is_mel = tr.role in {"vocal", "melody", "solo"}
        for n in tr.notes:
            if not (start_measure <= n.measure <= end_measure):
                continue
            rel_s = max(0.0, n.start_sec - start_sec)
            if rel_s >= dur_sec:
                continue
            note_dur = max(0.12, min(n.end_sec - n.start_sec, dur_sec - rel_s))
            start_idx = int(rel_s * sr)
            tone = (
                _render_bass_note(int(n.midi), note_dur, sr, velocity=0.35)
                if is_bass
                else _render_epiano_note(int(n.midi), note_dur, sr, velocity=0.28 if is_mel else 0.18, is_melody=is_mel)
            )
            end_idx = min(total_samples, start_idx + tone.shape[0])
            if end_idx > start_idx:
                mix[start_idx:end_idx] += tone[: end_idx - start_idx]
                rendered_any_notes = True

    if not rendered_any_notes and (not role_filter or role_filter in {"mix", "harmony", "piano"}):
        for ch in ir.harmonic_events():
            if not (start_measure <= ch.measure <= end_measure):
                continue
            rel_s = max(0.0, ch.start_sec - start_sec)
            if rel_s >= dur_sec:
                continue
            ch_dur = max(0.25, min(ch.end_sec - ch.start_sec, dur_sec - rel_s))
            _, _, midis = parse_chord_symbol(ch.symbol)
            start_idx = int(rel_s * sr)
            for v_idx, midi in enumerate(midis):
                tone = _render_epiano_note(midi, ch_dur, sr, velocity=0.2 if v_idx == 0 else 0.15)
                end_idx = min(total_samples, start_idx + tone.shape[0])
                if end_idx > start_idx:
                    mix[start_idx:end_idx] += tone[: end_idx - start_idx]

    peak = float(np.max(np.abs(mix))) if mix.size else 1.0
    if peak > 1e-6:
        mix = np.tanh((mix / peak) * 1.1) * 0.82
    sf.write(str(output_wav), mix.astype(np.float32), sr, subtype="PCM_16")
    return output_wav, round(start_sec, 3), round(end_sec, 3)

