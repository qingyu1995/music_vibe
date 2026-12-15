"""Ground-truth annotation I/O and MIREX-style scoring (via `mir_eval`) for timeline & harmony facts.

This module lets Music Vibe be scored against *real* annotated recordings, not only the
synthetic benchmark tracks:

* chord annotations in the standard `.lab` format (``start end label`` with Harte labels such as
  ``C:maj``, ``A:min7``, ``D:7/3``, ``N``; plain lead-sheet symbols like ``Am7`` or ``G/B`` are
  also accepted and converted),
* beat annotations (one time per line, optional 2nd column = position in bar, 1 = downbeat),
* a global key string (``"Eb major"``) and/or key-region `.lab` files (``start end Eb:maj``).

`mir_eval` is an optional dependency (``pip install music-vibe[eval]``). Without it, only a
duration-weighted chord-root score is computed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from music_vibe.theory.ir import MusicalIR
from music_vibe.theory.music_utils import TONIC_TO_PC

try:  # pragma: no cover - import guard
    import mir_eval  # type: ignore[import-untyped]

    HAVE_MIR_EVAL = True
except ImportError:  # pragma: no cover - optional dependency
    mir_eval = None
    HAVE_MIR_EVAL = False


# Semitone above the root -> Harte scale degree (used for slash-chord bass notes)
_DEGREE_BY_SEMITONE = ("1", "b2", "2", "b3", "3", "4", "b5", "5", "b6", "6", "b7", "7")

# Music Vibe IR chord quality -> Harte shorthand (+ optional extensions)
IR_QUALITY_TO_HARTE: dict[str, str] = {
    "maj": "maj",
    "min": "min",
    "maj7": "maj7",
    "min7": "min7",
    "dom7": "7",
    "maj_add9": "maj(9)",
    "sus4": "sus4",
    "sus2": "sus2",
    "dim": "dim",
    "aug": "aug",
    "maj9": "maj9",
    "min9": "min9",
    "dom9": "9",
    "dom13": "13",
    "dom7#11": "7(#11)",
    "dom7alt": "7(b9,#9,b13)",
    "m7b5": "hdim7",
    "dim7": "dim7",
    "maj6": "maj6",
    "min6": "min6",
}

# Lead-sheet suffix -> Harte shorthand. Ordered: longest / most specific first.
_SUFFIX_TO_HARTE: tuple[tuple[str, str], ...] = (
    ("maj13", "maj13"),
    ("maj9", "maj9"),
    ("maj7#11", "maj7(#11)"),
    ("maj7", "maj7"),
    ("M9", "maj9"),
    ("M7", "maj7"),
    ("Δ9", "maj9"),
    ("Δ7", "maj7"),
    ("Δ", "maj7"),
    ("m(maj7)", "minmaj7"),
    ("mmaj7", "minmaj7"),
    ("mM7", "minmaj7"),
    ("m7b5", "hdim7"),
    ("ø7", "hdim7"),
    ("ø", "hdim7"),
    ("m11", "min11"),
    ("m9", "min9"),
    ("m7", "min7"),
    ("min7", "min7"),
    ("m6", "min6"),
    ("madd9", "min(9)"),
    ("min", "min"),
    ("dim7", "dim7"),
    ("o7", "dim7"),
    ("°7", "dim7"),
    ("dim", "dim"),
    ("°", "dim"),
    ("aug7", "aug(b7)"),
    ("aug", "aug"),
    ("+", "aug"),
    ("7alt", "7(b9,#9,b13)"),
    ("7#11", "7(#11)"),
    ("7(#11)", "7(#11)"),
    ("7b9", "7(b9)"),
    ("7#9", "7(#9)"),
    ("7b13", "7(b13)"),
    ("7sus4", "sus4(b7)"),
    ("13", "13"),
    ("11", "11"),
    ("9", "9"),
    ("7", "7"),
    ("6/9", "maj6(9)"),
    ("69", "maj6(9)"),
    ("6", "maj6"),
    ("add9", "maj(9)"),
    ("sus4", "sus4"),
    ("sus2", "sus2"),
    ("sus", "sus4"),
    ("5", "(1,5)"),
    ("m", "min"),
    ("maj", "maj"),
    ("", "maj"),
)

_SYMBOL_RE = re.compile(r"^([A-Ga-g])([#b♯♭]?)(.*?)(?:/([A-Ga-g][#b♯♭]?))?$")


def _norm_note(note: str) -> str:
    note = note.strip().replace("♯", "#").replace("♭", "b")
    return note[:1].upper() + note[1:]


def _bass_degree(root: str, bass: str | None) -> str:
    if not bass:
        return ""
    r_pc = TONIC_TO_PC.get(_norm_note(root))
    b_pc = TONIC_TO_PC.get(_norm_note(bass))
    if r_pc is None or b_pc is None or r_pc == b_pc:
        return ""
    return "/" + _DEGREE_BY_SEMITONE[(b_pc - r_pc) % 12]


def symbol_to_harte(symbol: str) -> str:
    """Convert a lead-sheet chord symbol (``Am7``, ``G/B``, ``B7#11``) to a Harte label.

    Labels already in Harte syntax (contain ``:``) and ``N``/``X`` are returned unchanged.
    """
    s = symbol.strip()
    if not s or s in {"N", "X", "N.C.", "NC"}:
        return "N" if s != "X" else "X"
    if ":" in s:
        return s
    m = _SYMBOL_RE.match(s)
    if not m:
        return "X"
    letter, acc, suffix, bass = m.groups()
    root = _norm_note(letter + acc)
    suffix = suffix.strip().replace(" ", "")
    shorthand = "maj"
    for token, harte in _SUFFIX_TO_HARTE:
        if suffix == token:
            shorthand = harte
            break
    else:
        for token, harte in _SUFFIX_TO_HARTE:
            if token and suffix.startswith(token):
                shorthand = harte
                break
    return f"{root}:{shorthand}{_bass_degree(root, bass)}"


def ir_chord_to_harte(root: str, quality: str, bass: str | None = None) -> str:
    shorthand = IR_QUALITY_TO_HARTE.get(quality, "maj")
    return f"{_norm_note(root)}:{shorthand}{_bass_degree(root, bass)}"


# ---------------------------------------------------------------------------
# Annotation containers & loaders
# ---------------------------------------------------------------------------


@dataclass
class ChordAnnotation:
    intervals: np.ndarray  # shape (n, 2) seconds
    labels: list[str]

    @classmethod
    def from_segments(cls, segments: list[tuple[float, float, str]]) -> ChordAnnotation:
        if not segments:
            return cls(np.zeros((0, 2)), [])
        arr = np.array([[s, e] for s, e, _ in segments], dtype=float)
        return cls(arr, [symbol_to_harte(lab) for _, _, lab in segments])


@dataclass
class ReferenceAnnotation:
    """Everything known about a reference recording (all parts optional except chords)."""

    chords: ChordAnnotation
    beats: np.ndarray | None = None
    downbeats: np.ndarray | None = None
    beats_per_bar: int | None = None
    pickup_beats: int | None = None
    global_key: str | None = None  # "Eb major"
    key_regions: list[tuple[float, float, str]] = field(default_factory=list)  # (s, e, "D major")


def _read_rows(path: Path) -> list[list[str]]:
    rows: list[list[str]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        rows.append(line.split())
    return rows


def load_chord_lab(path: Path) -> ChordAnnotation:
    segs = [(float(r[0]), float(r[1]), r[2]) for r in _read_rows(path) if len(r) >= 3]
    return ChordAnnotation.from_segments(segs)


def load_beats(path: Path) -> tuple[np.ndarray, np.ndarray | None, int | None]:
    """Return (beats, downbeats or None, beats_per_bar or None)."""
    rows = [r for r in _read_rows(path) if r]
    beats = np.array([float(r[0]) for r in rows], dtype=float)
    if not rows or len(rows[0]) < 2:
        return beats, None, None
    positions = [int(float(r[1])) for r in rows]
    downbeats = np.array([float(r[0]) for r, p in zip(rows, positions, strict=True) if p == 1])
    return beats, downbeats, (max(positions) if positions else None)


def parse_key_label(text: str) -> str:
    """Accept ``Eb:maj`` / ``Eb:min`` / ``Eb major`` / ``Ebm`` and return ``"Eb major"``."""
    t = text.strip()
    if ":" in t:
        tonic, mode = t.split(":", 1)
        return f"{_norm_note(tonic)} {'minor' if mode.startswith('min') else 'major'}"
    parts = t.split()
    if len(parts) == 2:
        return f"{_norm_note(parts[0])} {parts[1].lower()}"
    if t.endswith("m") and len(t) <= 3:
        return f"{_norm_note(t[:-1])} minor"
    return f"{_norm_note(t)} major"


def load_key_regions(path: Path) -> list[tuple[float, float, str]]:
    return [
        (float(r[0]), float(r[1]), parse_key_label(" ".join(r[2:])))
        for r in _read_rows(path)
        if len(r) >= 3
    ]


# ---------------------------------------------------------------------------
# IR -> estimate conversion
# ---------------------------------------------------------------------------


def ir_chord_annotation(ir: MusicalIR) -> ChordAnnotation:
    """Convert IR harmony (incl. barline continuations, which are merged) into intervals/labels."""
    segs: list[tuple[float, float, str]] = []
    for c in sorted(ir.harmony, key=lambda c: c.start_sec):
        label = ir_chord_to_harte(c.root, c.quality, c.bass)
        if segs and segs[-1][2] == label and abs(segs[-1][1] - c.start_sec) < 0.05:
            segs[-1] = (segs[-1][0], c.end_sec, label)
        else:
            segs.append((c.start_sec, c.end_sec, label))
    if not segs:
        return ChordAnnotation(np.zeros((0, 2)), [])
    return ChordAnnotation(np.array([[s, e] for s, e, _ in segs], dtype=float), [lab for *_, lab in segs])


def _ir_local_key_at(ir: MusicalIR, t: float) -> str:
    for r in ir.key_regions:
        if r.start_sec - 1e-6 <= t < r.end_sec + 1e-6:
            return r.label
    return ir.metadata.global_key.label


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------


def _root_overlap_score(ref: ChordAnnotation, est: ChordAnnotation, step: float = 0.05) -> float:
    """Dependency-free duration-weighted chord-root accuracy (sampled every `step` seconds)."""
    if not len(ref.labels) or not len(est.labels):
        return 0.0
    hits = total = 0
    t_end = float(ref.intervals[-1, 1])
    t = float(ref.intervals[0, 0])
    while t < t_end:
        r_idx = np.searchsorted(ref.intervals[:, 0], t, side="right") - 1
        e_idx = np.searchsorted(est.intervals[:, 0], t, side="right") - 1
        r_lab = ref.labels[r_idx] if r_idx >= 0 else "N"
        if r_lab not in {"N", "X"}:
            total += 1
            e_lab = est.labels[e_idx] if 0 <= e_idx < len(est.labels) else "N"
            r_root = TONIC_TO_PC.get(r_lab.split(":")[0])
            e_root = TONIC_TO_PC.get(e_lab.split(":")[0])
            if r_root is not None and r_root == e_root:
                hits += 1
        t += step
    return round(hits / total, 4) if total else 0.0


def score_chords(ref: ChordAnnotation, est: ChordAnnotation) -> dict[str, float]:
    """MIREX chord metrics (duration-weighted) incl. inversion-aware ``majmin_inv``."""
    out: dict[str, float] = {"root_overlap": _root_overlap_score(ref, est)}
    if not HAVE_MIR_EVAL or not len(ref.labels) or not len(est.labels):
        return out
    scores = mir_eval.chord.evaluate(ref.intervals, ref.labels, est.intervals, est.labels)
    for key in ("root", "majmin", "majmin_inv", "thirds", "sevenths", "mirex", "seg"):
        if key in scores:
            out[key] = round(float(scores[key]), 4)
    return out


def score_beats(
    ref_beats: np.ndarray,
    est_beats: np.ndarray,
    ref_downbeats: np.ndarray | None = None,
    est_downbeats: np.ndarray | None = None,
) -> dict[str, float]:
    if not HAVE_MIR_EVAL or ref_beats is None or not len(ref_beats):
        return {}
    out = {"beat_f_measure": round(float(mir_eval.beat.f_measure(ref_beats, est_beats)), 4)}
    if ref_downbeats is not None and est_downbeats is not None and len(ref_downbeats):
        out["downbeat_f_measure"] = round(
            float(mir_eval.beat.f_measure(ref_downbeats, est_downbeats)), 4
        )
    return out


def score_key(ref_key: str, est_key: str) -> float | None:
    """MIREX weighted key score (1 exact, 0.5 fifth, 0.3 relative, 0.2 parallel)."""
    if not HAVE_MIR_EVAL:
        return 1.0 if ref_key == est_key else 0.0
    return round(float(mir_eval.key.weighted_score(ref_key, est_key)), 4)


def score_key_regions(
    ref_regions: list[tuple[float, float, str]], ir: MusicalIR, step: float = 0.1
) -> float | None:
    """Fraction of reference time where the IR's local key exactly matches the reference."""
    if not ref_regions:
        return None
    hits = total = 0
    for s, e, label in ref_regions:
        t = s
        while t < e:
            total += 1
            hits += int(_ir_local_key_at(ir, t) == label)
            t += step
    return round(hits / total, 4) if total else None


def evaluate_ir(ir: MusicalIR, ref: ReferenceAnnotation) -> dict[str, float | int | str | None]:
    """Score an analyzed IR against a reference annotation; returns a flat metrics dict."""
    est_chords = ir_chord_annotation(ir)
    metrics: dict[str, float | int | str | None] = {
        f"chord_{k}": v for k, v in score_chords(ref.chords, est_chords).items()
    }

    est_beats = np.array([b.time_sec for b in ir.timeline.beats], dtype=float)
    est_downbeats = np.array(
        [m.start_sec for m in ir.timeline.measures if not m.is_pickup], dtype=float
    )
    if ref.beats is not None:
        metrics.update(score_beats(ref.beats, est_beats, ref.downbeats, est_downbeats))

    metrics["beats_per_bar_detected"] = ir.timeline.beats_per_bar
    metrics["pickup_beats_detected"] = ir.timeline.pickup_beats
    if ref.beats_per_bar is not None:
        metrics["beats_per_bar_reference"] = ref.beats_per_bar
        metrics["meter_correct"] = float(ref.beats_per_bar == ir.timeline.beats_per_bar)
    if ref.pickup_beats is not None:
        metrics["pickup_beats_reference"] = ref.pickup_beats
        metrics["pickup_correct"] = float(ref.pickup_beats == ir.timeline.pickup_beats)

    metrics["key_detected"] = ir.metadata.global_key.label
    if ref.global_key:
        metrics["key_reference"] = ref.global_key
        metrics["key_weighted_score"] = score_key(ref.global_key, ir.metadata.global_key.label)
    region_acc = score_key_regions(ref.key_regions, ir)
    if region_acc is not None:
        metrics["key_region_accuracy"] = region_acc
        metrics["key_regions_detected"] = " | ".join(
            f"m.{r.start_measure}-{r.end_measure} {r.label}" for r in ir.key_regions
        )
    return metrics
