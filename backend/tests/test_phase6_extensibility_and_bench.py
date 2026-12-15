"""Phase 6 tests: R&B/Neo-Soul plugin, zero-core-change genre extensibility, and laptop benchmarks."""

from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi.testclient import TestClient

from music_vibe.api.app import create_app
from music_vibe.bench import (
    DEFAULT_BENCHMARK_SCENARIOS,
    GENRE_BENCHMARK_SCENARIOS,
    render_benchmark_markdown,
    run_laptop_benchmark,
    synthesize_benchmark_track,
)
from music_vibe.config import Settings
from music_vibe.profiles import GenreProfile, default_profile_registry
from music_vibe.theory import MusicalIR, PassResult, default_analyzer_registry
from music_vibe.theory.ir import (
    ChordEvent,
    KeyInfo,
    MeasureInfo,
    TheoryFinding,
    Timeline,
    TrackMetadata,
)


def test_rnb_neosoul_profile_and_voicing_pass() -> None:
    assert default_profile_registry.has("rnb_neosoul")
    profile = default_profile_registry.get("rnb_neosoul")
    assert profile.display_name == "R&B / Neo-Soul"
    assert "neosoul_voicing" in profile.analyzer_passes

    ir = MusicalIR(
        metadata=TrackMetadata(
            title="Neo-Soul Unit Check",
            duration_sec=8.0,
            genre_profile="rnb_neosoul",
            has_vocals=True,
            bpm_global=92.0,
            global_key=KeyInfo(tonic="Eb", mode="major"),
        ),
        timeline=Timeline(
            measures=[
                MeasureInfo(number=i + 1, start_sec=i * 2.0, end_sec=(i + 1) * 2.0)
                for i in range(4)
            ]
        ),
        harmony=[
            ChordEvent(id="c1", measure=1, start_sec=0.0, end_sec=2.0, symbol="Abmaj9", root="Ab", quality="maj9"),
            ChordEvent(id="c2", measure=2, start_sec=2.0, end_sec=4.0, symbol="Gm7", root="G", quality="min7"),
            ChordEvent(id="c3", measure=3, start_sec=4.0, end_sec=6.0, symbol="Fm9", root="F", quality="min9"),
            ChordEvent(id="c4", measure=4, start_sec=6.0, end_sec=8.0, symbol="Ebmaj9", root="Eb", quality="maj9"),
        ],
    )

    results = default_analyzer_registry.run_all(ir, profile)
    pass_ids = [r.pass_id for r in results]
    assert "neosoul_voicing" in pass_ids
    assert pass_ids.index("functional_harmony") < pass_ids.index("neosoul_voicing")

    finding_types = {f.type for f in ir.theory_findings}
    assert "neosoul_extended_color" in finding_types
    assert "neosoul_stepwise_walkdown" in finding_types


class _CustomSoloPianoPass:
    """Custom pass registered dynamically to prove zero-core-change extensibility."""

    id = "solo_piano_texture"
    depends_on: tuple[str, ...] = ("functional_harmony",)

    def should_run(self, ir: MusicalIR, profile: GenreProfile) -> bool:
        return profile.id == "solo_piano"

    def run(self, ir: MusicalIR, profile: GenreProfile) -> PassResult:
        ir.theory_findings.append(
            TheoryFinding(
                id="find_solo_piano_texture",
                category="arrangement",
                type="solo_piano_voicing",
                importance=0.85,
                measure_range=(1, max(1, len(ir.harmony))),
                time_range=(0.0, max(1.0, ir.metadata.duration_sec)),
                recommended_visual_focus="chord_voicing",
                summary="Solo piano plugin pass executed cleanly without modifying core pipeline or UI.",
            )
        )
        return PassResult(pass_id=self.id, findings_added=1)


def test_zero_core_change_custom_genre_plugin_end_to_end(tmp_path: Path) -> None:
    """Register a brand-new 4th genre profile + custom analyzer at runtime and run the full stack."""
    custom_profile = GenreProfile(
        id="solo_piano",
        display_name="Solo Piano",
        description="Instrumental solo piano repertoire with zero vocal analysis overhead.",
        stem_roles=("piano",),
        quantize_grid=4,
        swing_expected=False,
        chord_vocabulary="jazz_full",
        vocal_analysis_mode="off",
        default_notation="western",
        supported_notations=("western", "jianpu", "dual_western_jianpu"),
        analyzer_passes=(
            "key_mode",
            "functional_harmony",
            "solo_piano_texture",
            "progression_pattern",
            "melodic_contour",
            "vocal_performance",
        ),
        default_visual_focus="chord_voicing",
        essay_focus_points=("Two-hand voicing balance and pedaling harmony",),
    )

    default_profile_registry.register(custom_profile, overwrite=True)
    default_analyzer_registry.register(_CustomSoloPianoPass(), overwrite=True)

    try:
        settings = Settings(data_dir=tmp_path / "data")
        app = create_app(settings)
        wav_path = tmp_path / "piano.wav"
        synthesize_benchmark_track(DEFAULT_BENCHMARK_SCENARIOS[1], wav_path)

        with TestClient(app) as client:
            # 1) API /api/profiles automatically surfaces the new plugin to the Web UI
            profs = client.get("/api/profiles").json()
            assert any(p["id"] == "solo_piano" for p in profs)

            # 2) Full pipeline executes with zero core edits
            created = client.post(
                "/api/projects",
                files={"file": ("piano.wav", wav_path.read_bytes(), "audio/wav")},
                data={"title": "Nocturne Plugin Test", "genre_profile": "solo_piano", "auto_analyze": "false"},
            )
            assert created.status_code == 201
            pid = created.json()["id"]

            asyncio.run(app.state.orchestrator.run_analysis(pid))

            ir_json = client.get(f"/api/projects/{pid}/analysis").json()
            assert ir_json["metadata"]["genre_profile"] == "solo_piano"
            assert ir_json["vocal_analysis"]["present"] is False
            assert any(f["type"] == "solo_piano_voicing" for f in ir_json["theory_findings"])

            # 3) Downstream sheet music, essay, and 4K storyboard all work seamlessly
            assert client.get(f"/api/projects/{pid}/sheet-music?format=western").status_code == 200
            essay = client.get(f"/api/projects/{pid}/essay").json()
            assert essay["validation"]["invalid_count"] == 0
            draft = client.get(f"/api/projects/{pid}/video/draft").json()
            assert draft["video_config"]["resolution"] == "3840x2160"
            assert draft["video_config"]["show_vocal_hud"] is False
    finally:
        # Cleanly restore global registries for test isolation
        default_profile_registry._profiles.pop("solo_piano", None)
        default_analyzer_registry._passes.pop("solo_piano_texture", None)


def test_laptop_benchmark_harness_accuracy_and_ram_budget() -> None:
    report = run_laptop_benchmark(GENRE_BENCHMARK_SCENARIOS)
    assert report.within_laptop_ram_budget is True
    assert report.max_peak_rss_mb < 4096.0
    assert len(report.results) == 3

    for r in report.results:
        assert r.timings.total_sec > 0.0
        assert r.accuracy.key_tonic_match is True
        assert r.accuracy.chord_root_accuracy >= 0.85
        assert r.accuracy.vocal_detection_correct is True
        assert r.accuracy.essay_invalid_citations == 0
        assert r.accuracy.storyboard_valid is True

    md = render_benchmark_markdown(report)
    assert "Music Vibe — Laptop Benchmark & Accuracy Report" in md
    assert "rnb_neosoul" in md
