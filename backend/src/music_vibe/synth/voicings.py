"""Chord symbol parser and ergonomic piano voicing generator for A/B Q&A synthesis."""

from __future__ import annotations

import re

from music_vibe.theory.music_utils import PC_FLATS, PC_SHARPS, TONIC_TO_PC

_CHORD_RE = re.compile(r"^\s*([A-Ga-g])([#b♯♭]?)(.*?)(?:/([A-Ga-g][#b♯♭]?))?\s*$")

# Ordered longest-match / most-specific quality intervals (semitones from root)
_QUALITY_RULES: tuple[tuple[str, tuple[int, ...]], ...] = (
    ("maj13", (0, 4, 7, 11, 14, 21)),
    ("maj9", (0, 4, 7, 11, 14)),
    ("maj7#11", (0, 4, 7, 11, 18)),
    ("maj7", (0, 4, 7, 11)),
    ("Δ7", (0, 4, 7, 11)),
    ("Δ9", (0, 4, 7, 11, 14)),
    ("m11", (0, 3, 7, 10, 14, 17)),
    ("m9", (0, 3, 7, 10, 14)),
    ("m7b5", (0, 3, 6, 10)),
    ("ø7", (0, 3, 6, 10)),
    ("ø", (0, 3, 6, 10)),
    ("m(maj7)", (0, 3, 7, 11)),
    ("m7", (0, 3, 7, 10)),
    ("min7", (0, 3, 7, 10)),
    ("m6", (0, 3, 7, 9)),
    ("dim7", (0, 3, 6, 9)),
    ("o7", (0, 3, 6, 9)),
    ("dim", (0, 3, 6)),
    ("aug7", (0, 4, 8, 10)),
    ("aug", (0, 4, 8)),
    ("+", (0, 4, 8)),
    ("7alt", (0, 4, 10, 13, 15, 20)),
    ("7#11", (0, 4, 7, 10, 18)),
    ("7(#11)", (0, 4, 7, 10, 18)),
    ("7b9", (0, 4, 7, 10, 13)),
    ("7#9", (0, 4, 7, 10, 15)),
    ("7b13", (0, 4, 7, 10, 20)),
    ("13", (0, 4, 7, 10, 14, 21)),
    ("9", (0, 4, 7, 10, 14)),
    ("7sus4", (0, 5, 7, 10)),
    ("7", (0, 4, 7, 10)),
    ("6/9", (0, 4, 7, 9, 14)),
    ("6", (0, 4, 7, 9)),
    ("add9", (0, 4, 7, 14)),
    ("sus4", (0, 5, 7)),
    ("sus2", (0, 2, 7)),
    ("5", (0, 7)),
    ("min", (0, 3, 7)),
    ("m", (0, 3, 7)),
)


def _normalize_note(name: str) -> str:
    clean = name.strip().replace("♯", "#").replace("♭", "b")
    if not clean:
        return "C"
    return clean[0].upper() + clean[1:]


def parse_chord_symbol(symbol: str) -> tuple[str, list[str], list[int]]:
    """Parse a Pop/Jazz chord symbol into `(root, pitch_classes, midi_voicing)`.

    Returns an ergonomic closed/semi-open piano voicing (bass around C3 + upper
    chord tones around C4–C5) suitable for audio synthesis and keyboard visualization.
    """
    cleaned = symbol.strip()
    match = _CHORD_RE.match(cleaned)
    if not match:
        # Fallback C major triad if a symbolic Roman numeral or free text is passed
        return "C", ["C", "E", "G"], [48, 60, 64, 67]

    root_letter, acc, rest, slash_bass = match.groups()
    acc_norm = acc.replace("♯", "#").replace("♭", "b")
    root = f"{root_letter.upper()}{acc_norm}"
    root_pc = TONIC_TO_PC.get(root, 0)

    qual_raw = rest.strip().replace(" ", "")
    qual_lower = qual_raw.lower()
    # Normalize unicode symbols
    qual_check = qual_lower.replace("♯", "#").replace("♭", "b")

    intervals: tuple[int, ...] = (0, 4, 7)
    if qual_check:
        # Handle uppercase M7 / Maj7 before lowercase matching
        if qual_raw.startswith(("M7", "Maj7", "Δ7")):
            intervals = (0, 4, 7, 11)
        elif qual_raw.startswith(("M9", "Maj9", "Δ9")):
            intervals = (0, 4, 7, 11, 14)
        else:
            for token, ivals in _QUALITY_RULES:
                if qual_check == token.lower() or qual_check.startswith(token.lower()):
                    intervals = ivals
                    break
            # Apply extra alterations if present in parentheses or suffixes
            extra: list[int] = list(intervals)
            if "#11" in qual_check and 18 not in extra:
                extra.append(18)
            if "b9" in qual_check and 13 not in extra:
                extra.append(13)
            if "#9" in qual_check and 15 not in extra:
                extra.append(15)
            if "b13" in qual_check and 20 not in extra:
                extra.append(20)
            intervals = tuple(extra)

    use_flats = "b" in root or root in {"F", "Bb", "Eb", "Ab", "Db", "Gb"}
    pc_names = PC_FLATS if use_flats else PC_SHARPS

    seen_pcs: list[int] = []
    pitch_classes: list[str] = []
    for semi in intervals:
        pc = (root_pc + semi) % 12
        if pc not in seen_pcs:
            seen_pcs.append(pc)
            pitch_classes.append(pc_names[pc])

    # Build ergonomic MIDI voicing: bass note in octave 3 (48..59) + upper voicing in octave 4
    bass_pc = TONIC_TO_PC.get(_normalize_note(slash_bass), root_pc) if slash_bass else root_pc
    bass_midi = 48 + bass_pc
    if bass_midi > 55:
        bass_midi -= 12  # Keep bass warm in E2..G3

    upper_midi: list[int] = []
    base_upper = 60 + root_pc
    if base_upper > 67:
        base_upper -= 12
    for semi in intervals:
        note_midi = base_upper + semi
        while note_midi > 79:
            note_midi -= 12
        if note_midi not in upper_midi:
            upper_midi.append(note_midi)

    voicing = [bass_midi, *sorted(upper_midi)]
    return root, pitch_classes, voicing


def describe_harmonic_contrast(
    orig_symbol: str,
    orig_pcs: list[str],
    alt_symbol: str,
    alt_pcs: list[str],
    *,
    language: str = "en",
) -> str:
    """Produce a concise, musically grounded comparison of common tones and shifts."""
    orig_pc_nums = {TONIC_TO_PC.get(_normalize_note(p), -1) for p in orig_pcs} - {-1}
    alt_pc_nums = {TONIC_TO_PC.get(_normalize_note(p), -1) for p in alt_pcs} - {-1}

    shared = [p for p in orig_pcs if TONIC_TO_PC.get(_normalize_note(p), -1) in alt_pc_nums]
    unique_orig = [p for p in orig_pcs if TONIC_TO_PC.get(_normalize_note(p), -1) not in alt_pc_nums]
    unique_alt = [p for p in alt_pcs if TONIC_TO_PC.get(_normalize_note(p), -1) not in orig_pc_nums]

    if language.strip().lower().startswith("zh"):
        parts_zh: list[str] = []
        if shared:
            parts_zh.append(f"共同保留音为 {', '.join(shared[:3])}")
        if unique_orig and unique_alt:
            parts_zh.append(
                f"{orig_symbol} 突出 {', '.join(unique_orig[:3])}，而 {alt_symbol} 转向 {', '.join(unique_alt[:3])}"
            )
        elif unique_orig:
            parts_zh.append(f"{orig_symbol} 增添了色彩音 {', '.join(unique_orig[:3])}")
        if not parts_zh:
            return f"请对比聆听 {orig_symbol} 与 {alt_symbol} 在和声张力与声部进行上的差异。"
        return "核心和声对比：" + "；".join(parts_zh) + "。"

    parts: list[str] = []
    if shared:
        parts.append(f"shared guide tones ({', '.join(shared[:3])})")
    if unique_orig and unique_alt:
        parts.append(
            f"{orig_symbol} highlights {', '.join(unique_orig[:3])} while {alt_symbol} shifts to {', '.join(unique_alt[:3])}"
        )
    elif unique_orig:
        parts.append(f"{orig_symbol} adds color tones {', '.join(unique_orig[:3])}")
    if not parts:
        return f"Compare {orig_symbol} against {alt_symbol} to hear the difference in tension and voice-leading."
    return "Key harmonic contrast: " + "; ".join(parts) + "."


def build_styled_voicing(
    symbol: str,
    voicing_style: str = "default",
    *,
    pedal_bass: str | None = None,
) -> tuple[str, list[str], int, list[int]]:
    """Build `(root, pitch_classes, bass_midi, upper_midis)` for a chord under a voicing style.

    Supported styles: `default`, `close`, `open_spread`, `shell`, `quartal`, `power`, `arpeggio`.
    """
    root, pcs, base_voicing = parse_chord_symbol(symbol)
    bass_midi = base_voicing[0] if base_voicing else 48
    upper = list(base_voicing[1:]) if len(base_voicing) > 1 else [60, 64, 67]

    if pedal_bass:
        ped_pc = TONIC_TO_PC.get(_normalize_note(pedal_bass), 0)
        bass_midi = 48 + ped_pc
        if bass_midi > 55:
            bass_midi -= 12

    style = (voicing_style or "default").strip().lower()
    if style in {"default", "close"}:
        return root, pcs, bass_midi, upper

    root_pc = TONIC_TO_PC.get(root, 0)
    upper_pcs = [(m - root_pc) % 12 for m in upper]

    if style == "open_spread":
        # Drop-2 / wide orchestral spacing across ~1.5 octaves
        if len(upper) >= 4:
            # Drop the 2nd highest note down an octave, lift top note if tight
            spread = sorted([upper[0], upper[2] - 12, upper[1], upper[3] + (12 if upper[3] - upper[0] < 10 else 0)])
            spread = [m + 12 if m < 52 else m for m in spread]
            return root, pcs, bass_midi, sorted(set(spread))
        if len(upper) == 3:
            # Open triad: root, fifth, tenth (3rd up an octave)
            return root, pcs, bass_midi, sorted({upper[0], upper[2], upper[1] + 12})
        return root, pcs, bass_midi, upper

    if style == "shell":
        # Jazz guide-tone shell: 3rd + 7th (+ 9th/6th color if present), omitting doubled root/5th
        shell_tones = [m for m, iv in zip(upper, upper_pcs, strict=False) if iv in {3, 4, 9, 10, 11, 2}]
        if len(shell_tones) < 2:
            shell_tones = upper[1:] if len(upper) > 1 else upper
        return root, pcs, bass_midi, sorted(set(shell_tones))

    if style == "quartal":
        # Stacked perfect 4ths (McCoy Tyner / Neo-Soul modal color) anchored on chord's 3rd or root
        anchor = next((m for m, iv in zip(upper, upper_pcs, strict=False) if iv in {3, 4}), upper[0])
        while anchor > 64:
            anchor -= 12
        quartal = [anchor, anchor + 5, anchor + 10, anchor + 15]
        return root, pcs, bass_midi, quartal

    if style == "power":
        # Open fifths / anthem power chord (root + 5th + octave)
        base = 55 + root_pc if root_pc <= 5 else 48 + root_pc
        return root, pcs, bass_midi, [base, base + 7, base + 12]

    if style == "arpeggio":
        # Full ordered chord tones with octave top for flowing arpeggiation
        arp = sorted(set(upper))
        if arp and arp[-1] - arp[0] < 12:
            arp.append(arp[0] + 12)
        return root, pcs, bass_midi, arp

    return root, pcs, bass_midi, upper


def build_walking_bass_line(start_bass: int, target_bass: int, beats: int = 4) -> list[int]:
    """Generate a musically smooth walking-bass MIDI line from `start_bass` to `target_bass`."""
    if beats <= 1:
        return [start_bass]
    fifth = start_bass + 7 if start_bass + 7 <= 57 else start_bass - 5
    third = start_bass + 4 if start_bass + 4 <= 56 else start_bass + 3
    # Half-step chromatic approach into target_bass on the final beat
    approach = target_bass - 1 if target_bass >= start_bass else target_bass + 1
    if approach < 36:
        approach = target_bass + 1
    if beats == 2:
        return [start_bass, approach]
    if beats == 3:
        return [start_bass, fifth, approach]
    return [start_bass, third, fifth, approach]

