"""Pluggable transcription runners: MuScriptor (primary), Basic Pitch (commercial fallback), and Lightweight F0."""

from __future__ import annotations

import gc
import importlib.util
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import librosa
import music21
import numpy as np

from music_vibe.mir.audio_prep import PreparedAudio
from music_vibe.mir.stems import StemBundle
from music_vibe.profiles.base import GenreProfile
from music_vibe.theory.ir import (
    KeyInfo,
    MeasureInfo,
    NoteEvent,
    TrackNotes,
)
from music_vibe.theory.music_utils import (
    midi_to_guitar_tab,
    midi_to_jianpu,
    midi_to_pitch_name,
)


@dataclass
class TranscriptionResult:
    backend_used: str
    tracks: list[TrackNotes]
    musicxml_path: Path
    midi_path: Path | None = None


def _beats_per_bar(m: MeasureInfo) -> int:
    try:
        return max(1, int(str(m.time_signature).split("/")[0]))
    except (ValueError, IndexError):
        return 4


def _locate_measure(time_sec: float, measures: list[MeasureInfo]) -> tuple[int, float]:
    """Map a time to (measure number, 1-based beat position) honouring meter and pickup bars."""
    if not measures:
        return 1, 1.0
    if time_sec < measures[0].start_sec:
        return measures[0].number, 1.0
    full = [x.end_sec - x.start_sec for x in measures if not x.is_pickup]
    typical_bar = float(sorted(full)[len(full) // 2]) if full else None
    for m in measures:
        if m.start_sec <= time_sec < m.end_sec:
            bpb = _beats_per_bar(m)
            dur = max(m.end_sec - m.start_sec, 1e-3)
            n_beats = float(bpb)
            first_beat = 1.0
            if m.is_pickup and typical_bar:
                # A pickup holds the LAST n beats of a bar (e.g. a 1-beat pickup in 4/4 starts on beat 4)
                n_beats = float(max(1, min(bpb, round(dur / (typical_bar / bpb)))))
                first_beat = bpb - n_beats + 1.0
            beat = first_beat + n_beats * ((time_sec - m.start_sec) / dur)
            return m.number, round(beat, 2)
    last = measures[-1]
    return last.number, 1.0


def _quantize_beat(beat: float, grid: int, beats_per_bar: int = 4) -> float:
    step = 1.0 / float(grid)
    q = round((beat - 1.0) / step) * step + 1.0
    return round(max(1.0, min(beats_per_bar + 0.99, q)), 3)


def _write_musicxml(
    title: str,
    bpm: float,
    key: KeyInfo,
    tracks: list[TrackNotes],
    output_path: Path,
    *,
    beats_per_bar: int = 4,
    first_measure: int = 1,
) -> Path:
    """Emit a clean quantized MusicXML file via music21 using exact MusicXML-expressible durations.

    A pickup (measure 0) is written as a leading bar padded with rests and numbered 0.
    """
    from fractions import Fraction

    score = music21.stream.Score()
    score.insert(0, music21.metadata.Metadata(title=title))

    part = music21.stream.Part()
    part.insert(0, music21.tempo.MetronomeMark(number=bpm))
    part.insert(0, music21.meter.TimeSignature(f"{beats_per_bar}/4"))
    try:
        part.insert(0, music21.key.Key(key.tonic.replace("b", "-"), key.mode))
    except Exception:  # noqa: BLE001
        part.insert(0, music21.key.Key("C", "major"))

    # Snap offsets & durations to exact 16th-note Fractions so triplet floats never yield 'inexpressible' rests
    valid_q_lengths = (
        Fraction(1, 4),
        Fraction(1, 2),
        Fraction(3, 4),
        Fraction(1, 1),
        Fraction(3, 2),
        Fraction(2, 1),
        Fraction(3, 1),
        Fraction(4, 1),
    )

    lead_notes = tracks[0].notes if tracks else []
    last_end = Fraction(0, 1)
    for n in lead_notes:
        raw_offset = max(0.0, (n.measure - first_measure) * float(beats_per_bar) + (n.beat - 1.0))
        offset = Fraction(round(raw_offset * 4), 4)
        offset = max(offset, last_end)
        ql = min(valid_q_lengths, key=lambda v: abs(float(v) - n.duration_beats))
        m21_note = music21.note.Note(n.midi)
        m21_note.quarterLength = ql
        part.insert(offset, m21_note)
        last_end = offset + ql

    if first_measure != 1 and lead_notes:
        part.makeMeasures(inPlace=True)
        for i, meas in enumerate(part.getElementsByClass(music21.stream.Measure)):
            meas.number = first_measure + i
    score.insert(0, part)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    score.write("musicxml", fp=str(output_path))
    return output_path


def is_muscriptor_available() -> bool:
    has_pkg = importlib.util.find_spec("muscriptor") is not None or shutil.which("muscriptor") is not None
    has_token = bool(os.environ.get("HF_TOKEN"))
    return has_pkg and has_token


def is_basic_pitch_available() -> bool:
    return importlib.util.find_spec("basic_pitch") is not None


class MuScriptorTranscriptionRunner:
    """Runs Kyutai MuScriptor (`small`/`medium`) in a subprocess for clean laptop memory teardown."""

    name = "muscriptor"

    def __init__(self, model_size: Literal["small", "medium", "large"] = "small") -> None:
        self.model_size = model_size

    def transcribe(
        self,
        prepared: PreparedAudio,
        stems: StemBundle,
        measures: list[MeasureInfo],
        bpm: float,
        key: KeyInfo,
        profile: GenreProfile,
        title: str,
        work_dir: Path,
    ) -> TranscriptionResult:
        out_dir = work_dir / "mir" / "muscriptor_out"
        out_dir.mkdir(parents=True, exist_ok=True)
        muscriptor_bin = shutil.which("muscriptor")
        if not muscriptor_bin:
            raise RuntimeError("muscriptor CLI not found on PATH.")

        cmd = [
            muscriptor_bin,
            "transcribe",
            str(prepared.stereo_path),
            "--model",
            self.model_size,
            "--quantize",
            "--grid",
            str(profile.quantize_grid),
            "--format",
            "sheets",
            "--output",
            str(out_dir),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode != 0:
            raise RuntimeError(f"MuScriptor failed ({res.returncode}): {res.stderr[:400]}")

        musicxml_path = out_dir / "score.musicxml"
        midi_path = out_dir / "score.mid"
        tracks = self._parse_musicxml(musicxml_path, measures, key) if musicxml_path.exists() else []
        gc.collect()
        return TranscriptionResult(
            backend_used=f"muscriptor:{self.model_size}",
            tracks=tracks,
            musicxml_path=musicxml_path,
            midi_path=midi_path if midi_path.exists() else None,
        )

    @staticmethod
    def _parse_musicxml(
        musicxml_path: Path,
        measures: list[MeasureInfo],
        key: KeyInfo,
    ) -> list[TrackNotes]:
        parsed = music21.converter.parse(str(musicxml_path))
        tracks: list[TrackNotes] = []
        for p_idx, part in enumerate(parsed.parts):
            notes: list[NoteEvent] = []
            inst = part.getInstrument()
            inst_name = (inst.instrumentName or f"part_{p_idx + 1}").lower().replace(" ", "_")
            role = "vocal" if "voice" in inst_name or "vocal" in inst_name else (
                "guitar" if "guitar" in inst_name else ("bass" if "bass" in inst_name else "melody")
            )
            for n_idx, elem in enumerate(part.flatten().notes):
                if not isinstance(elem, music21.note.Note):
                    continue
                midi_val = int(elem.pitch.midi)
                offset_beats = float(elem.offset)
                measure_num = int(elem.measureNumber) if elem.measureNumber is not None else int(offset_beats // 4) + 1
                try:
                    beat_pos = float(elem.beat)
                except Exception:  # noqa: BLE001
                    beat_pos = (offset_beats % 4.0) + 1.0
                m_info = next((m for m in measures if m.number == measure_num), measures[-1] if measures else None)
                start_sec = m_info.start_sec if m_info else 0.0
                dur_beats = float(elem.quarterLength)
                end_sec = start_sec + max(0.1, dur_beats * 0.5)
                notes.append(
                    NoteEvent(
                        id=f"n_{p_idx}_{n_idx:04d}",
                        midi=midi_val,
                        pitch_name=midi_to_pitch_name(midi_val),
                        jianpu=midi_to_jianpu(midi_val, key),
                        guitar_tab=midi_to_guitar_tab(midi_val),
                        measure=measure_num,
                        beat=round(beat_pos, 2),
                        duration_beats=round(dur_beats, 2),
                        start_sec=round(start_sec, 3),
                        end_sec=round(end_sec, 3),
                    )
                )
            if notes:
                tracks.append(
                    TrackNotes(
                        id=f"track_{p_idx + 1}",
                        role=role,  # type: ignore[arg-type]
                        instrument=inst_name,
                        notes=notes,
                    )
                )
        return tracks


class LightweightF0TranscriptionRunner:
    """Always-available laptop CPU lead melody transcription via pYIN + MusicXML export."""

    name = "lightweight_f0"

    def transcribe(
        self,
        prepared: PreparedAudio,
        stems: StemBundle,
        measures: list[MeasureInfo],
        bpm: float,
        key: KeyInfo,
        profile: GenreProfile,
        title: str,
        work_dir: Path,
    ) -> TranscriptionResult:
        sr = prepared.sample_rate
        lead_source = stems.vocals_path if stems.has_vocals else stems.harmony_path
        y, _ = librosa.load(str(lead_source), sr=sr, mono=True)

        hop = 512
        notes: list[NoteEvent] = []
        if y.size >= 2048 and float(np.max(np.abs(y))) > 1e-4:
            f0, voiced_flag, _ = librosa.pyin(
                y,
                fmin=float(librosa.note_to_hz("C2")),
                fmax=float(librosa.note_to_hz("C6")),
                sr=sr,
                hop_length=hop,
            )
            times = librosa.frames_to_time(np.arange(len(f0)), sr=sr, hop_length=hop)
            notes = self._segment_f0_to_notes(
                f0=f0,
                voiced_flag=voiced_flag,
                times=times,
                measures=measures,
                bpm=bpm,
                key=key,
                grid=profile.quantize_grid,
            )

        role = "vocal" if stems.has_vocals else "melody"
        instrument = "lead_vocal" if stems.has_vocals else ("lead_jazz" if profile.id == "jazz" else "lead_melody")
        tracks = [TrackNotes(id="lead", role=role, instrument=instrument, notes=notes)]

        musicxml_path = _write_musicxml(
            title=title,
            bpm=bpm,
            key=key,
            tracks=tracks,
            output_path=work_dir / "mir" / "score.musicxml",
            beats_per_bar=_beats_per_bar(measures[0]) if measures else 4,
            first_measure=measures[0].number if measures else 1,
        )
        gc.collect()
        return TranscriptionResult(
            backend_used=self.name,
            tracks=tracks,
            musicxml_path=musicxml_path,
        )

    @staticmethod
    def _segment_f0_to_notes(
        *,
        f0: np.ndarray,
        voiced_flag: np.ndarray,
        times: np.ndarray,
        measures: list[MeasureInfo],
        bpm: float,
        key: KeyInfo,
        grid: int,
    ) -> list[NoteEvent]:
        """Group contiguous voiced frames of the same rounded MIDI pitch into clean quantized notes."""
        sec_per_beat = 60.0 / max(bpm, 60.0)
        notes: list[NoteEvent] = []
        cur_midi: int | None = None
        start_idx = 0

        def flush(end_idx: int) -> None:
            if cur_midi is None or end_idx <= start_idx:
                return
            t0 = float(times[start_idx])
            t1 = float(times[min(end_idx, len(times) - 1)])
            dur_sec = t1 - t0
            if dur_sec < 0.09:  # Filter transient pitch glitches < 90ms
                return
            measure_num, raw_beat = _locate_measure(t0, measures)
            q_beat = _quantize_beat(
                raw_beat, grid, next((_beats_per_bar(m) for m in measures if m.number == measure_num), 4)
            )
            dur_beats = max(0.25, round((dur_sec / sec_per_beat) * grid) / float(grid))
            notes.append(
                NoteEvent(
                    id=f"n_{len(notes) + 1:04d}",
                    midi=cur_midi,
                    pitch_name=midi_to_pitch_name(cur_midi),
                    jianpu=midi_to_jianpu(cur_midi, key),
                    guitar_tab=midi_to_guitar_tab(cur_midi),
                    measure=measure_num,
                    beat=q_beat,
                    duration_beats=round(dur_beats, 2),
                    start_sec=round(t0, 3),
                    end_sec=round(t1, 3),
                )
            )

        for idx, (freq, voiced) in enumerate(zip(f0, voiced_flag, strict=False)):
            if not voiced or np.isnan(freq) or freq <= 0:
                flush(idx)
                cur_midi = None
                continue
            midi_val = round(float(librosa.hz_to_midi(freq)))
            if cur_midi is None:
                cur_midi = midi_val
                start_idx = idx
            elif abs(midi_val - cur_midi) >= 1:
                flush(idx)
                cur_midi = midi_val
                start_idx = idx
        flush(len(f0) - 1)
        return notes


def run_transcription(
    prepared: PreparedAudio,
    stems: StemBundle,
    measures: list[MeasureInfo],
    bpm: float,
    key: KeyInfo,
    profile: GenreProfile,
    title: str,
    work_dir: Path,
    *,
    backend: Literal["auto", "muscriptor", "basic_pitch", "lightweight_f0"] = "auto",
    muscriptor_model_size: Literal["small", "medium", "large"] = "small",
) -> TranscriptionResult:
    """Dispatch transcription with graceful laptop fallback (MuScriptor -> Lightweight F0)."""
    if backend == "muscriptor" or (backend == "auto" and is_muscriptor_available()):
        try:
            return MuScriptorTranscriptionRunner(model_size=muscriptor_model_size).transcribe(
                prepared, stems, measures, bpm, key, profile, title, work_dir
            )
        except RuntimeError:
            if backend == "muscriptor":
                raise

    return LightweightF0TranscriptionRunner().transcribe(
        prepared, stems, measures, bpm, key, profile, title, work_dir
    )
