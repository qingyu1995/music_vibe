"""Laptop performance and musical accuracy benchmark utilities."""

from music_vibe.bench.runner import (
    DEFAULT_BENCHMARK_SCENARIOS,
    GENRE_BENCHMARK_SCENARIOS,
    TIMELINE_HARMONY_SCENARIOS,
    AccuracyMetrics,
    BenchmarkScenario,
    LaptopBenchmarkReport,
    StageTimings,
    TrackBenchmarkResult,
    render_benchmark_markdown,
    run_laptop_benchmark,
    synthesize_benchmark_track,
)

__all__ = [
    "DEFAULT_BENCHMARK_SCENARIOS",
    "GENRE_BENCHMARK_SCENARIOS",
    "TIMELINE_HARMONY_SCENARIOS",
    "AccuracyMetrics",
    "BenchmarkScenario",
    "LaptopBenchmarkReport",
    "StageTimings",
    "TrackBenchmarkResult",
    "render_benchmark_markdown",
    "run_laptop_benchmark",
    "synthesize_benchmark_track",
]
