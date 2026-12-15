"""Composable DAG-ordered AnalyzerRegistry and conditional VocalPerformancePass."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from music_vibe.theory.ir import MusicalIR, TheoryFinding

if TYPE_CHECKING:
    from music_vibe.profiles.base import GenreProfile


@dataclass
class PassResult:
    pass_id: str
    skipped: bool = False
    reason: str | None = None
    findings_added: int = 0
    notes: list[str] = field(default_factory=list)


@runtime_checkable
class AnalysisPass(Protocol):
    """Plugin interface for composable music theory and vocal performance analyzers."""

    id: str
    depends_on: tuple[str, ...]

    def should_run(self, ir: MusicalIR, profile: GenreProfile) -> bool:
        """Return False to skip conditionally (e.g., vocal pass on pure instrumentals)."""

    def run(self, ir: MusicalIR, profile: GenreProfile) -> PassResult:
        """Mutate/enrich ir in place and return a summary PassResult."""


class AnalyzerRegistry:
    """DAG-ordered registry of AnalysisPass plugins."""

    def __init__(self) -> None:
        self._passes: dict[str, AnalysisPass] = {}

    def register(self, analyzer: AnalysisPass, *, overwrite: bool = False) -> None:
        if analyzer.id in self._passes and not overwrite:
            raise ValueError(f"AnalysisPass '{analyzer.id}' is already registered.")
        self._passes[analyzer.id] = analyzer

    def get(self, pass_id: str) -> AnalysisPass:
        if pass_id not in self._passes:
            raise KeyError(f"Unknown analysis pass '{pass_id}'.")
        return self._passes[pass_id]

    def list_passes(self) -> list[str]:
        return list(self._passes.keys())

    def resolve_execution_order(self, requested_ids: tuple[str, ...] | list[str]) -> list[AnalysisPass]:
        """Topologically sort requested passes and their transitive dependencies."""
        needed: set[str] = set()
        stack = list(requested_ids)
        while stack:
            pid = stack.pop()
            if pid in needed:
                continue
            if pid not in self._passes:
                raise KeyError(f"AnalysisPass '{pid}' not found in registry.")
            needed.add(pid)
            stack.extend(self._passes[pid].depends_on)

        in_degree: dict[str, int] = {pid: 0 for pid in needed}
        dependents: dict[str, list[str]] = {pid: [] for pid in needed}
        for pid in needed:
            for dep in self._passes[pid].depends_on:
                if dep in needed:
                    in_degree[pid] += 1
                    dependents[dep].append(pid)

        queue: deque[str] = deque(sorted(pid for pid, deg in in_degree.items() if deg == 0))
        ordered: list[AnalysisPass] = []
        while queue:
            pid = queue.popleft()
            ordered.append(self._passes[pid])
            for nxt in sorted(dependents[pid]):
                in_degree[nxt] -= 1
                if in_degree[nxt] == 0:
                    queue.append(nxt)

        if len(ordered) != len(needed):
            raise ValueError("Cyclic dependency detected in AnalyzerRegistry.")
        return ordered

    def run_all(self, ir: MusicalIR, profile: GenreProfile) -> list[PassResult]:
        """Execute all passes configured by profile in topological order."""
        ordered = self.resolve_execution_order(profile.analyzer_passes)
        results: list[PassResult] = []
        for analyzer in ordered:
            if not analyzer.should_run(ir, profile):
                results.append(PassResult(pass_id=analyzer.id, skipped=True, reason="Condition not met"))
                continue
            results.append(analyzer.run(ir, profile))
        return results


class VocalPerformancePass:
    """Conditional vocal analysis pass — active on vocal tracks (default on in Modern Pop)."""

    id = "vocal_performance"
    depends_on: tuple[str, ...] = ("key_mode",)

    def should_run(self, ir: MusicalIR, profile: GenreProfile) -> bool:
        if profile.vocal_analysis_mode == "off":
            return False
        return bool(ir.metadata.has_vocals or ir.vocal_analysis.present)

    def run(self, ir: MusicalIR, profile: GenreProfile) -> PassResult:
        ir.vocal_analysis.present = True
        added = 0
        for event in ir.vocal_analysis.events:
            finding_id = f"find_{event.id}"
            if any(f.id == finding_id for f in ir.theory_findings):
                continue
            ir.theory_findings.append(
                TheoryFinding(
                    id=finding_id,
                    category="vocal",
                    type=event.technique,
                    importance=0.90,
                    measure_range=event.measure_range,
                    time_range=event.time_range,
                    recommended_visual_focus="vocal_performance",
                    summary=event.critique,
                    evidence=event.metrics,
                )
            )
            added += 1
        return PassResult(
            pass_id=self.id,
            findings_added=added,
            notes=[f"Vocal performance pass active ({len(ir.vocal_analysis.events)} events)"],
        )


def create_default_analyzer_registry() -> AnalyzerRegistry:
    from music_vibe.theory.analyzers import (
        ArrangementPass,
        FunctionalHarmonyPass,
        JazzHarmonyPass,
        KeyCenterModulationPass,
        KeyModePass,
        MelodicContourPass,
        ModalInterchangePass,
        NeoSoulVoicingPass,
        ProgressionPatternPass,
    )
    from music_vibe.theory.composition import FormPhrasePass, MotifPass

    registry = AnalyzerRegistry()
    registry.register(KeyModePass())
    registry.register(KeyCenterModulationPass())
    registry.register(FunctionalHarmonyPass())
    registry.register(ModalInterchangePass())
    registry.register(JazzHarmonyPass())
    registry.register(NeoSoulVoicingPass())
    registry.register(ProgressionPatternPass())
    registry.register(MelodicContourPass())
    registry.register(MotifPass())
    registry.register(FormPhrasePass())
    registry.register(ArrangementPass())
    registry.register(VocalPerformancePass())
    return registry


default_analyzer_registry = create_default_analyzer_registry()
