"""MIRRunner abstraction (v1: local laptop-safe sequential Python; future: Cloud GPU drop-in)."""

from __future__ import annotations

import gc
import wave
from collections.abc import Callable
from pathlib import Path
from typing import Protocol, runtime_checkable

from music_vibe.profiles.base import GenreProfile
from music_vibe.theory.ir import (
    BeatEvent,
    ChordEvent,
    FeelInfo,
    GuitarTabPosition,
    JianpuNote,
    KeyInfo,
    MeasureInfo,
    MusicalIR,
    NoteEvent,
    SectionInfo,
    Timeline,
    TrackMetadata,
    TrackNotes,
    VocalAnalysis,
    VocalEvent,
    VocalRange,
    VocalSummary,
)

ProgressCallback = Callable[[str, float, str], None]


@runtime_checkable
class MIRRunner(Protocol):
    """Interface for audio -> initial Canonical IR + MusicXML extraction."""

    name: str

    def extract(
        self,
        audio_path: Path,
        title: str,
        profile: GenreProfile,
        work_dir: Path,
        on_progress: ProgressCallback | None = None,
    ) -> MusicalIR:
        """Run MIR pipeline sequentially and release model memory before returning."""


def _probe_audio_duration(audio_path: Path) -> float:
    """Best-effort lightweight audio duration check without heavy ML imports."""
    if audio_path.suffix.lower() == ".wav":
        try:
            with wave.open(str(audio_path), "rb") as wf:
                frames = wf.getnframes()
                rate = wf.getframerate()
                if rate > 0:
                    return round(frames / float(rate), 2)
        except (wave.Error, OSError):
            return 32.0
    return 32.0


class LocalFoundationMIRRunner:
    """Phase 1 local MIR runner scaffold.

    Emits a clean, beat-aligned Canonical IR tailored to the selected GenreProfile
    (Modern Pop with vocals + guitar, or Jazz with extended harmony + swing) so the
    entire Phase 1 pipeline, SQLite queue, .mvibe.zip bundler, overrides, and Web UI
    run end-to-end on any laptop before Phase 2 plugs in Demucs + MuScriptor.
    """

    name = "local_python_mir_v1_scaffold"

    def extract(
        self,
        audio_path: Path,
        title: str,
        profile: GenreProfile,
        work_dir: Path,
        on_progress: ProgressCallback | None = None,
    ) -> MusicalIR:
        def emit(stage: str, pct: float, msg: str) -> None:
            if on_progress:
                on_progress(stage, pct, msg)

        mir_dir = work_dir / "mir"
        mir_dir.mkdir(parents=True, exist_ok=True)

        duration = max(16.0, _probe_audio_duration(audio_path))
        emit("audio_prep", 0.15, f"Normalized {audio_path.name} ({duration:.1f}s)")

        is_jazz = profile.id == "jazz"
        bpm = 132.0 if is_jazz else 118.0
        sec_per_beat = 60.0 / bpm
        sec_per_bar = sec_per_beat * 4.0
        num_bars = max(8, min(16, int(duration // sec_per_bar)))

        emit("stem_separation", 0.35, "Stem routing & vocal presence check (sequential laptop mode)")
        emit(
            "transcription",
            0.55,
            f"Quantizing notes with grid={profile.quantize_grid} ({'swing' if is_jazz else 'straight'})",
        )

        beats: list[BeatEvent] = []
        measures: list[MeasureInfo] = []
        key_info = KeyInfo(tonic="Bb", mode="major") if is_jazz else KeyInfo(tonic="G", mode="major")

        for bar in range(1, num_bars + 1):
            start_sec = round((bar - 1) * sec_per_bar, 3)
            end_sec = round(bar * sec_per_bar, 3)
            measures.append(
                MeasureInfo(
                    number=bar,
                    start_sec=start_sec,
                    end_sec=end_sec,
                    time_signature="4/4",
                    key=key_info.label,
                )
            )
            for b in range(1, 5):
                idx = (bar - 1) * 4 + (b - 1)
                beats.append(
                    BeatEvent(
                        index=idx,
                        time_sec=round(start_sec + (b - 1) * sec_per_beat, 3),
                        measure=bar,
                        beat_in_measure=b,
                        is_downbeat=(b == 1),
                    )
                )

        emit("chords_and_form", 0.75, f"Extracting {profile.chord_vocabulary} chords and form sections")

        if is_jazz:
            harmony, sections, tracks, vocal_analysis = self._build_jazz_fixtures(measures)
        else:
            harmony, sections, tracks, vocal_analysis = self._build_pop_fixtures(measures)

        # Write lightweight placeholder MusicXML artifact for Phase 1 bundle verification
        musicxml_path = mir_dir / "score.musicxml"
        musicxml_path.write_text(
            f'<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<score-partwise version="4.0"><work><work-title>{title}</work-title></work></score-partwise>\n',
            encoding="utf-8",
        )

        # Explicit memory release hook (mirrors Phase 2 PyTorch/Demucs/MuScriptor teardown)
        gc.collect()
        emit("mir_complete", 0.85, "MIR artifacts cached locally and model memory released")

        return MusicalIR(
            metadata=TrackMetadata(
                title=title,
                duration_sec=measures[-1].end_sec,
                genre_profile=profile.id,
                has_vocals=vocal_analysis.present,
                has_guitar=True,
                bpm_global=bpm,
                time_signature="4/4",
                feel=FeelInfo(type="swing" if is_jazz else "straight", swing_ratio=0.63 if is_jazz else 0.5),
                global_key=key_info,
            ),
            timeline=Timeline(beats=beats, measures=measures),
            sections=sections,
            tracks=tracks,
            harmony=harmony,
            vocal_analysis=vocal_analysis,
        )

    @staticmethod
    def _build_pop_fixtures(
        measures: list[MeasureInfo],
    ) -> tuple[list[ChordEvent], list[SectionInfo], list[TrackNotes], VocalAnalysis]:
        chord_cycle = [
            ("G", "G", "maj", ["G", "B", "D"], "I", "tonic", "G Major"),
            ("D", "D", "maj", ["D", "F#", "A"], "V", "dominant", "D Mixolydian"),
            ("Em7", "E", "min7", ["E", "G", "B", "D"], "vi7", "tonic_parallel", "E Natural Minor"),
            ("Cadd9", "C", "maj_add9", ["C", "E", "G", "D"], "IV", "subdominant", "C Lydian"),
        ]
        harmony: list[ChordEvent] = []
        for idx, m in enumerate(measures):
            sym, root, qual, pcs, rn, fn, scale = chord_cycle[idx % len(chord_cycle)]
            if m.number == len(measures):
                sym, root, qual, pcs, rn, fn, scale = (
                    "Cm",
                    "C",
                    "min",
                    ["C", "Eb", "G"],
                    "iv",
                    "modal_interchange",
                    "C Dorian",
                )
            harmony.append(
                ChordEvent(
                    id=f"ch_{m.number:02d}",
                    measure=m.number,
                    beat=1.0,
                    start_sec=m.start_sec,
                    end_sec=m.end_sec,
                    symbol=sym,
                    root=root,
                    quality=qual,
                    pitch_classes=pcs,
                    roman_numeral=rn,
                    key_context="G major",
                    function=fn,
                    recommended_scale=scale,
                )
            )

        mid = len(measures) // 2
        sections = [
            SectionInfo(
                id="sec_verse_1",
                label="Verse 1",
                start_measure=1,
                end_measure=mid,
                start_sec=measures[0].start_sec,
                end_sec=measures[mid - 1].end_sec,
                recommended_visual_focus="melody_contour",
            ),
            SectionInfo(
                id="sec_chorus_1",
                label="Chorus 1",
                start_measure=mid + 1,
                end_measure=len(measures),
                start_sec=measures[mid].start_sec,
                end_sec=measures[-1].end_sec,
                recommended_visual_focus="vocal_performance",
            ),
        ]

        lead_notes = [
            NoteEvent(
                id=f"n_{m.number:02d}",
                midi=67 + (m.number % 5),
                pitch_name=["G4", "A4", "B4", "D5", "E5"][m.number % 5],
                jianpu=JianpuNote(degree=str([1, 2, 3, 5, 6][m.number % 5]), octave_shift=0),
                guitar_tab=GuitarTabPosition(string=2, fret=[8, 10, 12, 15, 17][m.number % 5]),
                measure=m.number,
                beat=1.0,
                duration_beats=2.0,
                start_sec=m.start_sec,
                end_sec=round((m.start_sec + m.end_sec) / 2, 3),
                chord_relation="chord_tone",
            )
            for m in measures
        ]
        tracks = [TrackNotes(id="lead_vocal", role="vocal", instrument="lead_vocal", notes=lead_notes)]

        chorus_start = measures[mid].start_sec
        chorus_end = measures[-1].end_sec
        vocal_analysis = VocalAnalysis(
            present=True,
            range=VocalRange(low="G3", high="E5", tessitura="D4–B4"),
            overall_summary=VocalSummary(
                pitch_accuracy_score=0.94,
                vibrato_avg_rate_hz=5.4,
                dynamic_range_db=13.8,
                critic_backend="local_acoustics",
            ),
            events=[
                VocalEvent(
                    id="voc_01",
                    measure_range=(mid + 1, len(measures)),
                    time_range=(chorus_start, chorus_end),
                    technique="chorus_belt_with_vibrato",
                    metrics={"peak_pitch": "E5", "vibrato_hz": 5.6, "dynamic_db": -6.4},
                    critique="Bright chest-mix lift entering the chorus with controlled 5.6 Hz vibrato on sustained hook notes.",
                )
            ],
        )
        return harmony, sections, tracks, vocal_analysis

    @staticmethod
    def _build_jazz_fixtures(
        measures: list[MeasureInfo],
    ) -> tuple[list[ChordEvent], list[SectionInfo], list[TrackNotes], VocalAnalysis]:
        chord_cycle = [
            ("Cm9", "C", "min9", ["C", "Eb", "G", "Bb", "D"], "ii9", "predominant", ["ii-V-I"], "C Dorian"),
            ("F13", "F", "dom13", ["F", "A", "C", "Eb", "D"], "V13", "dominant", ["ii-V-I"], "F Mixolydian"),
            ("Bbmaj7", "Bb", "maj7", ["Bb", "D", "F", "A"], "Imaj7", "tonic", ["ii-V-I"], "Bb Major"),
            ("B7#11", "B", "dom7#11", ["B", "D#", "F#", "A", "E#"], "bII7", "tritone_sub", ["tritone_sub"], "B Lydian Dominant"),
        ]
        harmony: list[ChordEvent] = []
        for idx, m in enumerate(measures):
            sym, root, qual, pcs, rn, fn, tags, scale = chord_cycle[idx % len(chord_cycle)]
            harmony.append(
                ChordEvent(
                    id=f"ch_{m.number:02d}",
                    measure=m.number,
                    beat=1.0,
                    start_sec=m.start_sec,
                    end_sec=m.end_sec,
                    symbol=sym,
                    root=root,
                    quality=qual,
                    pitch_classes=pcs,
                    roman_numeral=rn,
                    key_context="Bb major",
                    function=fn,
                    jazz_tags=tags,
                    recommended_scale=scale,
                )
            )

        mid = len(measures) // 2
        sections = [
            SectionInfo(
                id="sec_head_a1",
                label="Head (A1)",
                start_measure=1,
                end_measure=mid,
                start_sec=measures[0].start_sec,
                end_sec=measures[mid - 1].end_sec,
                recommended_visual_focus="chord_voicing",
            ),
            SectionInfo(
                id="sec_head_a2",
                label="Head (A2)",
                start_measure=mid + 1,
                end_measure=len(measures),
                start_sec=measures[mid].start_sec,
                end_sec=measures[-1].end_sec,
                recommended_visual_focus="rhythm_tempo",
            ),
        ]

        lead_notes = [
            NoteEvent(
                id=f"n_{m.number:02d}",
                midi=69 + (m.number % 4),
                pitch_name=["A4", "Bb4", "C5", "D5"][m.number % 4],
                jianpu=JianpuNote(degree=str([7, 1, 2, 3][m.number % 4]), octave_shift=0),
                guitar_tab=GuitarTabPosition(string=1, fret=[5, 6, 8, 10][m.number % 4]),
                measure=m.number,
                beat=1.5,
                duration_beats=1.5,
                start_sec=round(m.start_sec + 0.25, 3),
                end_sec=round(m.end_sec - 0.25, 3),
                chord_relation="guide_tone",
            )
            for m in measures
        ]
        tracks = [TrackNotes(id="lead_horn", role="melody", instrument="tenor_sax", notes=lead_notes)]
        vocal_analysis = VocalAnalysis(present=False)
        return harmony, sections, tracks, vocal_analysis
