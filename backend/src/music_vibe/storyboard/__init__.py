"""Video Draft Storyboard schema and deterministic starter generator."""

from __future__ import annotations

from music_vibe.profiles.base import GenreProfile
from music_vibe.storyboard.schema import (
    CalloutItem,
    QAComparisonOption,
    QAComparisonSegment,
    SceneSegment,
    StoryboardDraft,
    VideoConfig,
)
from music_vibe.theory.ir import MusicalIR


def build_initial_storyboard(ir: MusicalIR, profile: GenreProfile) -> StoryboardDraft:
    """Create a 4K UHD initial video draft from Canonical IR + GenreProfile."""
    scenes: list[SceneSegment] = []
    for idx, section in enumerate(ir.sections):
        prog_label: str | None = None
        for prog in ir.progressions:
            if prog.measure_range[0] <= section.end_measure and prog.measure_range[1] >= section.start_measure:
                prog_label = prog.label
                break
        scenes.append(
            SceneSegment(
                id=f"scene_{idx + 1}",
                section_id=section.id,
                title=section.label,
                start_measure=section.start_measure,
                end_measure=section.end_measure,
                start_sec=section.start_sec,
                end_sec=section.end_sec,
                notation_mode=profile.default_notation,
                visual_focus=section.recommended_visual_focus,
                progression_label=prog_label,
            )
        )

    callouts: list[CalloutItem] = []
    last_end = 0.0
    for idx, finding in enumerate(ir.theory_findings):
        start = max(finding.time_range[0], last_end + 1.5 if idx > 0 else 0.4)
        end = max(start + 3.8, min(finding.time_range[1], start + 6.5))
        cat = finding.category if finding.category in {"harmony", "melody", "rhythm", "vocal"} else "overview"
        callouts.append(
            CalloutItem(
                id=f"callout_{idx + 1}",
                start_sec=round(start, 2),
                end_sec=round(end, 2),
                anchor_measure=finding.measure_range[0],
                category=cat,  # type: ignore[arg-type]
                title=finding.type.replace("_", " ").title(),
                body=finding.summary,
                highlight_measures=list(range(finding.measure_range[0], finding.measure_range[1] + 1)),
            )
        )
        last_end = end

    return StoryboardDraft(
        video_config=VideoConfig(
            resolution="3840x2160",
            default_notation_mode=profile.default_notation,
            show_vocal_hud=ir.vocal_analysis.present,
        ),
        scenes=scenes,
        callouts=callouts,
    )


__all__ = [
    "CalloutItem",
    "QAComparisonOption",
    "QAComparisonSegment",
    "SceneSegment",
    "StoryboardDraft",
    "VideoConfig",
    "build_initial_storyboard",
]
