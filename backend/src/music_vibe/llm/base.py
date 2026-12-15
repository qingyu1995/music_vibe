"""Pluggable LLMProvider interface (Gemini, Claude, Antigravity handoff, and local grounded fallback)."""

from __future__ import annotations

import json
import uuid
from typing import Protocol, runtime_checkable

from music_vibe.profiles.base import GenreProfile
from music_vibe.storyboard.schema import QAComparisonOption, QAComparisonSegment
from music_vibe.theory.ir import MusicalIR


def build_fact_pack(ir: MusicalIR, profile: GenreProfile) -> str:
    """Create a compact, strictly verified ground-truth JSON summary for LLM prompting."""
    payload = {
        "title": ir.metadata.title,
        "genre_profile": profile.display_name,
        "key": ir.metadata.global_key.label,
        "key_confidence": ir.metadata.global_key.confidence,
        "bpm": ir.metadata.bpm_global,
        "time_signature": ir.metadata.time_signature,
        "pickup_beats": ir.timeline.pickup_beats,
        "meter_confidence": ir.timeline.meter_confidence,
        "key_regions": [
            {
                "start_measure": r.start_measure,
                "end_measure": r.end_measure,
                "key": r.label,
                "confidence": r.confidence,
            }
            for r in ir.key_regions
        ],
        "feel": ir.metadata.feel.model_dump(),
        "has_vocals": ir.vocal_analysis.present,
        "sections": [s.model_dump() for s in ir.sections],
        "progressions": [p.model_dump() for p in ir.progressions],
        "motifs": [m.model_dump() for m in ir.motifs],
        "harmony": [
            {
                "measure": c.measure,
                "beat": c.beat,
                "duration_beats": c.duration_beats,
                "symbol": c.symbol,
                "bass": c.bass,
                "inversion": c.inversion,
                "roman_numeral": c.roman_numeral,
                "function": c.function,
                "secondary_target": c.secondary_target,
                "key_context": c.key_context,
                "recommended_scale": c.recommended_scale,
                "confidence": c.confidence,
            }
            for c in ir.harmonic_events()
        ],
        "vocal_analysis": ir.vocal_analysis.model_dump() if ir.vocal_analysis.present else None,
        "arrangement": (
            {
                "source": ir.arrangement.source,
                "detected_roles": ir.arrangement.detected_roles,
                "energy_arc": ir.arrangement.energy_arc,
                "sections": [
                    {
                        "section_label": s.section_label,
                        "measure_range": list(s.measure_range),
                        "active_layers": s.active_layers,
                        "entered_layers": s.entered_layers,
                        "exited_layers": s.exited_layers,
                        "density_score": s.density_score,
                        "texture": s.texture,
                        "layer_roles": {
                            ly.role: ly.pattern_role for ly in s.layers if ly.active and ly.pattern_role
                        },
                    }
                    for s in ir.arrangement.sections
                ],
            }
            if ir.arrangement.source != "none"
            else None
        ),
        "theory_findings": [f.model_dump() for f in ir.theory_findings],
        "essay_focus_points": list(profile.essay_focus_points),
    }
    return json.dumps(payload, indent=2)


def _contains_cjk(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in text)


@runtime_checkable
class LLMProvider(Protocol):
    """Provider-agnostic interface for grounded theory essays and video draft Q&A."""

    provider_name: str

    async def generate_essay(
        self,
        ir: MusicalIR,
        profile: GenreProfile,
        *,
        depth: str = "intermediate",
        custom_focus: str | None = None,
        language: str = "en",
        style: str = "listening",
    ) -> str:
        """Synthesize a grounded Markdown music theory & vocal analysis essay."""

    async def answer_draft_qa(
        self,
        ir: MusicalIR,
        *,
        anchor_measure: int,
        question: str,
        alternative_chord: str | None = None,
        language: str = "en",
        what_if_type: str | None = None,
        voicing_style: str | None = None,
        bass_pattern: str | None = None,
        rhythm_style: str | None = None,
        arrangement_mode: str | None = None,
        pedal_bass: str | None = None,
    ) -> QAComparisonSegment:
        """Generate a Pause-and-Compare Q&A segment for the video timeline."""


class GroundedTemplateProvider:
    """Deterministic zero-key provider used in offline/test or Antigravity handoff mode.

    In Antigravity Plugin mode, this generates an immediate grounded draft that the
    Antigravity agent can then enrich directly via the `save_essay` / `save_storyboard`
    MCP tools with zero separate Cloud LLM API keys.
    """

    def __init__(self, provider_name: str = "antigravity_local_draft") -> None:
        self.provider_name = provider_name

    async def generate_essay(
        self,
        ir: MusicalIR,
        profile: GenreProfile,
        *,
        depth: str = "intermediate",
        custom_focus: str | None = None,
        language: str = "en",
        style: str = "listening",
    ) -> str:
        from music_vibe.essay.rubrics import render_grounded_template_essay

        return render_grounded_template_essay(
            ir,
            profile,
            depth=depth,
            custom_focus=custom_focus,
            generator_name=self.provider_name,
            language=language,
            style=style,
        )

    async def answer_draft_qa(
        self,
        ir: MusicalIR,
        *,
        anchor_measure: int,
        question: str,
        alternative_chord: str | None = None,
        language: str = "en",
        what_if_type: str | None = None,
        voicing_style: str | None = None,
        bass_pattern: str | None = None,
        rhythm_style: str | None = None,
        arrangement_mode: str | None = None,
        pedal_bass: str | None = None,
    ) -> QAComparisonSegment:
        from music_vibe.synth.voicings import describe_harmonic_contrast, parse_chord_symbol

        is_zh = language.strip().lower().startswith("zh") or _contains_cjk(question)
        effective_lang = "zh" if is_zh else "en"
        q_low = question.lower()

        chord = next((c for c in ir.harmony if c.measure == anchor_measure), ir.harmony[0] if ir.harmony else None)
        orig_symbol = chord.symbol if chord else "C"
        _, parsed_orig_pcs, _ = parse_chord_symbol(orig_symbol)
        orig_pcs = chord.pitch_classes if chord and chord.pitch_classes else parsed_orig_pcs
        trigger_sec = chord.start_sec if chord else 0.0

        # Infer arrangement/voicing/bass/rhythm what-if from natural-language question if unspecified
        eff_voicing = voicing_style or "default"
        eff_bass = bass_pattern or "default"
        eff_rhythm = rhythm_style or "default"
        eff_arr = arrangement_mode or "default"
        eff_pedal = pedal_bass
        eff_type = what_if_type

        if eff_bass == "default":
            if "whole note" in q_low or "whole-note" in q_low or "全音符" in question:
                eff_bass = "whole_note"
            elif "walking" in q_low or "步行低音" in question:
                eff_bass = "walking"
            elif "half note" in q_low or "二分音符" in question:
                eff_bass = "half_note"
            elif "octave" in q_low and "bass" in q_low:
                eff_bass = "octave_pulse"
            elif "pedal" in q_low or "持续低音" in question:
                eff_bass = "pedal"
                eff_pedal = eff_pedal or ir.metadata.global_key.tonic
            elif "drop bass" in q_low or "no bass" in q_low or "去掉贝斯" in question or "无低音" in question:
                eff_bass = "none"

        if eff_voicing == "default":
            if "shell" in q_low or "壳式" in question or "无根音" in question:
                eff_voicing = "shell"
            elif "open" in q_low or "spread" in q_low or "开放排布" in question:
                eff_voicing = "open_spread"
            elif "quartal" in q_low or "四度叠置" in question:
                eff_voicing = "quartal"
            elif "power chord" in q_low or "强力和弦" in question:
                eff_voicing = "power"
            elif "arpeggio" in q_low or "分解和弦" in question or "琶音" in question:
                eff_voicing = "arpeggio"

        if eff_rhythm == "default":
            if "bossa" in q_low:
                eff_rhythm = "bossa"
            elif "pad" in q_low or "sustained" in q_low or "长音铺底" in question:
                eff_rhythm = "sustained_pad"
            elif "arpeggio" in q_low or "分解" in question:
                eff_rhythm = "arpeggio_8th"
            elif "staccato" in q_low or "chop" in q_low or "切分短音" in question:
                eff_rhythm = "staccato_chop"
            elif "swing" in q_low or "摇摆" in question:
                eff_rhythm = "jazz_swing"

        if eff_arr == "default":
            if "bass and melody" in q_low or "drop chords" in q_low or "抽离和弦" in question:
                eff_arr = "bass_and_melody"
            elif "chords only" in q_low or "纯和弦" in question:
                eff_arr = "chords_only"
            elif "no melody" in q_low or "instrumental backing" in q_low or "去掉主旋律" in question:
                eff_arr = "no_melody"
            elif "octave up" in q_low or "高八度" in question:
                eff_arr = "octave_up"
            elif "octave down" in q_low or "低八度" in question:
                eff_arr = "octave_down"

        non_chord_what_if = (
            eff_voicing != "default"
            or eff_bass != "default"
            or eff_rhythm != "default"
            or eff_arr != "default"
            or eff_pedal is not None
        )

        if eff_type is None:
            if alternative_chord and alternative_chord.strip():
                eff_type = "chord_swap"
            elif eff_arr != "default":
                eff_type = "re_orchestration"
            elif eff_bass != "default" or eff_pedal is not None:
                eff_type = "bass_line"
            elif eff_voicing != "default":
                eff_type = "voicing"
            elif eff_rhythm != "default":
                eff_type = "rhythm"
            else:
                eff_type = "chord_swap"

        # For non-chord what-ifs, keep the same chord unless alternative_chord was also provided
        if alternative_chord and alternative_chord.strip():
            alt_symbol = alternative_chord.strip()
        elif non_chord_what_if and eff_type != "chord_swap":
            alt_symbol = orig_symbol
        elif "7" in orig_symbol and "maj7" not in orig_symbol.lower():
            alt_symbol = f"{ir.metadata.global_key.tonic}maj7"
        elif orig_symbol.endswith("m") or "m7" in orig_symbol:
            alt_symbol = orig_symbol.replace("m7", "7").replace("m", "")
        else:
            alt_symbol = f"{ir.metadata.global_key.tonic}m7"

        _, alt_pcs, _ = parse_chord_symbol(alt_symbol)
        roman_note = f" ({chord.roman_numeral})" if chord and chord.roman_numeral else ""

        # Build clear labels and musical explanation tailored to the what-if type
        style_tags: list[str] = []
        if eff_voicing != "default":
            style_tags.append(f"voicing={eff_voicing}")
        if eff_bass != "default":
            style_tags.append(f"bass={eff_bass}")
        if eff_pedal:
            style_tags.append(f"pedal={eff_pedal}")
        if eff_rhythm != "default":
            style_tags.append(f"rhythm={eff_rhythm}")
        if eff_arr != "default":
            style_tags.append(f"arrangement={eff_arr}")
        tag_desc = ", ".join(style_tags)

        if eff_type != "chord_swap" and alt_symbol == orig_symbol:
            if is_zh:
                explanation = (
                    f"在第 {anchor_measure} 小节保留和弦 {orig_symbol}{roman_note}，但将编排改为 {tag_desc}。"
                    "请连续对比试听原版 (A) 与改编方案 (B) 在织体空间、律动推进与声部层次上的差异。"
                )
                orig_label = f"原版 (A): {orig_symbol}"
                alt_label = f"对比方案 (B): {orig_symbol} ({tag_desc})"
            else:
                explanation = (
                    f"At measure {anchor_measure}, keeping {orig_symbol}{roman_note} while switching to {tag_desc} "
                    "reshapes groove, register spacing, and forward momentum without changing the underlying harmony. "
                    "Listen to Original (A) then Alternative (B) back-to-back."
                )
                orig_label = f"Original (A): {orig_symbol}"
                alt_label = f"Alternative (B): {orig_symbol} ({tag_desc})"
        else:
            contrast = describe_harmonic_contrast(
                orig_symbol, orig_pcs, alt_symbol, alt_pcs, language=effective_lang
            )
            extra_note = f" ({tag_desc})" if tag_desc else ""
            if is_zh:
                explanation = (
                    f"在第 {anchor_measure} 小节，{ir.metadata.global_key.label} 调性下的原版和弦 {orig_symbol}{roman_note} "
                    f"与替换方案 {alt_symbol}{extra_note} 会带来明显不同的色彩走向。{contrast} 请连续对比试听原版 (A) 与对比方案 (B)。"
                )
                orig_label = f"原版 (A): {orig_symbol}"
                alt_label = f"对比方案 (B): {alt_symbol}{extra_note}"
            else:
                explanation = (
                    f"At measure {anchor_measure}, {orig_symbol}{roman_note} shapes the phrase in {ir.metadata.global_key.label} "
                    f"differently than {alt_symbol}{extra_note}. {contrast} Listen to Original (A) then Alternative (B) back-to-back."
                )
                orig_label = f"Original (A): {orig_symbol}"
                alt_label = f"Alternative (B): {alt_symbol}{extra_note}"

        return QAComparisonSegment(
            id=f"qa_{uuid.uuid4().hex[:8]}",
            anchor_measure=anchor_measure,
            trigger_sec=trigger_sec,
            what_if_type=eff_type,  # type: ignore[arg-type]
            question=question,
            explanation=explanation,
            original=QAComparisonOption(
                label=orig_label,
                chord_symbol=orig_symbol,
                pitch_classes=orig_pcs,
            ),
            alternative=QAComparisonOption(
                label=alt_label,
                chord_symbol=alt_symbol,
                pitch_classes=alt_pcs,
                voicing_style=eff_voicing,  # type: ignore[arg-type]
                bass_pattern=eff_bass,  # type: ignore[arg-type]
                rhythm_style=eff_rhythm,  # type: ignore[arg-type]
                arrangement_mode=eff_arr,  # type: ignore[arg-type]
                pedal_bass=eff_pedal,
            ),
            duration_sec=12.0,
        )
