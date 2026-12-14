"""Shared pitch-class, movable-do Jianpu, and ergonomic Guitar TAB conversion utilities."""

from __future__ import annotations

from music_vibe.theory.ir import GuitarTabPosition, JianpuNote, KeyInfo

PC_SHARPS = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
PC_FLATS = ("C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B")

TONIC_TO_PC: dict[str, int] = {
    "C": 0,
    "C#": 1,
    "Db": 1,
    "D": 2,
    "D#": 3,
    "Eb": 3,
    "E": 4,
    "F": 5,
    "F#": 6,
    "Gb": 6,
    "G": 7,
    "G#": 8,
    "Ab": 8,
    "A": 9,
    "A#": 10,
    "Bb": 10,
    "B": 11,
}

MAJOR_DEGREE_MAP: dict[int, tuple[str, str]] = {
    0: ("1", ""),
    1: ("1", "#"),
    2: ("2", ""),
    3: ("3", "b"),
    4: ("3", ""),
    5: ("4", ""),
    6: ("4", "#"),
    7: ("5", ""),
    8: ("6", "b"),
    9: ("6", ""),
    10: ("7", "b"),
    11: ("7", ""),
}

# Standard guitar open-string MIDI pitches (String 1 = High E4=64 down to String 6 = Low E2=40)
GUITAR_OPEN_MIDI: tuple[tuple[int, int], ...] = (
    (1, 64),
    (2, 59),
    (3, 55),
    (4, 50),
    (5, 45),
    (6, 40),
)


def midi_to_pitch_name(midi: int) -> str:
    octave = (midi // 12) - 1
    return f"{PC_SHARPS[midi % 12]}{octave}"


def midi_to_jianpu(midi: int, key: KeyInfo) -> JianpuNote:
    """Convert MIDI pitch to movable-do Jianpu scale degree relative to the active key tonic."""
    tonic_pc = TONIC_TO_PC.get(key.tonic, 0)
    ref_tonic_midi = 60 + tonic_pc
    diff = midi - ref_tonic_midi
    octave_shift = diff // 12
    semi = diff % 12
    degree, accidental = MAJOR_DEGREE_MAP[semi]
    return JianpuNote(degree=degree, accidental=accidental, octave_shift=int(octave_shift))


def midi_to_guitar_tab(midi: int, preferred_fret: int = 5) -> GuitarTabPosition | None:
    """Assign an ergonomic guitar string/fret position closest to preferred_fret."""
    candidates: list[tuple[int, int, int]] = []
    for string_num, open_midi in GUITAR_OPEN_MIDI:
        fret = midi - open_midi
        if 0 <= fret <= 22:
            cost = abs(fret - preferred_fret) + (0 if fret <= 15 else 6)
            candidates.append((cost, string_num, fret))
    if not candidates:
        return None
    candidates.sort()
    _, best_string, best_fret = candidates[0]
    return GuitarTabPosition(string=best_string, fret=best_fret)
