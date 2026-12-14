"""Laptop RAM, stage runtime, and MIR/theory accuracy benchmark harness for Music Vibe."""

from __future__ import annotations

import asyncio
import gc
import platform
import resource
import sys
import tempfile
import time
import tracemalloc
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np
import soundfile as sf
from pydantic import BaseModel, Field

from music_vibe.essay import validate_and_hydrate_essay
from music_vibe.llm.base import GroundedTemplateProvider
from music_vibe.mir import LocalPythonMIRRunner
from music_vibe.notation import render_sheet_music
from music_vibe.profiles import default_profile_registry
from music_vibe.storyboard import build_initial_storyboard, validate_storyboard
from music_vibe.synth import parse_chord_symbol, synthesize_qa_comparison_audio
from music_vibe.theory import default_analyzer_registry
from music_vibe.theory.music_utils import TONIC_TO_PC


def _get_peak_rss_mb() -> float:
    """Return process peak resident set size in MiB (normalized across Linux/macOS)."""
    ru = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if sys.platform == "darwin":
        return round(ru / (1024.0 * 1024.0), 2)
    return round(ru / 1024.0, 2)


@dataclass(frozen=True)
class BenchmarkScenario:
    id: str
    title: str
    profile_id: str
    bpm: float
    key_tonic: str
    key_mode: Literal["major", "minor"]
    bar_chords: tuple[str, ...]
    has_vocals: bool
    swing_ratio: float = 0.50
    vibrato_hz: float = 5.4
    alt_qa_chord: str = "F7"


DEFAULT_BENCHMARK_SCENARIOS: tuple[BenchmarkScenario, ...] = (
    BenchmarkScenario(
        id="pop_axis_vocal",
        title="Pop Axis Vocal (G Major · 120 BPM)",
        profile_id="modern_pop",
        bpm=120.0,
        key_tonic="G",
        key_mode="major",
        bar_chords=("G", "D", "Em", "C", "G", "D", "Em", "C"),
        has_vocals=True,
        swing_ratio=0.50,
        vibrato_hz=5.5,
        alt_qa_chord="Cm",
    ),
    BenchmarkScenario(
        id="jazz_turnaround_inst",
        title="Jazz Turnaround Instrumental (Bb Major · 128 BPM)",
        profile_id="jazz",
        bpm=128.0,
        key_tonic="Bb",
        key_mode="major",
        bar_chords=("Cm7", "F7", "Bbmaj7", "B7#11", "Cm7", "F7", "Bbmaj7", "G7"),
        has_vocals=False,
        swing_ratio=0.63,
        alt_qa_chord="F7",
    ),
    BenchmarkScenario(
        id="rnb_neosoul_vocal",
        title="R&B / Neo-Soul Walkdown (Eb Major · 92 BPM)",
        profile_id="rnb_neosoul",
        bpm=92.0,
        key_tonic="Eb",
        key_mode="major",
        bar_chords=("Abmaj9", "Gm7", "Fm9", "Ebmaj9", "Abmaj9", "Gm7", "Fm9", "Bb13"),
        has_vocals=True,
        swing_ratio=0.58,
        vibrato_hz=5.2,
        alt_qa_chord="Ebmaj7",
    ),
)


class StageTimings(BaseModel):
    mir_sec: float
    theory_sec: float
    sheet_music_sec: float
    essay_sec: float
    storyboard_and_qa_sec: float
    total_sec: float


class AccuracyMetrics(BaseModel):
    gt_bpm: float
    detected_bpm: float
    bpm_error: float
    gt_key: str
    detected_key: str
    key_tonic_match: bool
    chord_root_accuracy: float
    gt_has_vocals: bool
    detected_has_vocals: bool
    vocal_detection_correct: bool
    detected_vibrato_hz: float | None = None
    essay_invalid_citations: int
    storyboard_valid: bool
    findings_count: int


class TrackBenchmarkResult(BaseModel):
    scenario_id: str
    title: str
    profile_id: str
    audio_duration_sec: float
    timings: StageTimings
    peak_python_heap_mb: float
    peak_rss_mb: float
    accuracy: AccuracyMetrics


class LaptopBenchmarkReport(BaseModel):
    platform: str
    python_version: str
    ram_budget_gb: float = 4.0
    max_peak_rss_mb: float
    within_laptop_ram_budget: bool
    results: list[TrackBenchmarkResult] = Field(default_factory=list)


def _midi_to_hz(midi: float) -> float:
    return 440.0 * (2.0 ** ((midi - 69.0) / 12.0))


def synthesize_benchmark_track(scenario: BenchmarkScenario, output_wav: Path, sr: int = 22050) -> float:
    """Synthesize a realistic multi-layered track with exact ground-truth BPM, chords, and vocals."""
    beat_sec = 60.0 / scenario.bpm
    bar_sec = beat_sec * 4.0
    total_sec = bar_sec * len(scenario.bar_chords)
    n_samples = round(total_sec * sr)
    mix = np.zeros(n_samples, dtype=np.float64)

    # 1) Percussive drum/pulse layer (kick on 1/3, crisp hi-hat/snare on 2/4 + off-beats)
    n_beats = len(scenario.bar_chords) * 4
    for b in range(n_beats):
        start_s = b * beat_sec
        start_i = int(start_s * sr)
        dur_i = min(int(0.09 * sr), n_samples - start_i)
        if dur_i <= 0:
            continue
        bt = np.arange(dur_i, dtype=np.float64) / sr
        if b % 2 == 0:
            # Kick impulse sweeping 115 Hz -> 48 Hz
            freq_env = 48.0 + 67.0 * np.exp(-38.0 * bt)
            phase = 2.0 * np.pi * np.cumsum(freq_env) / sr
            mix[start_i : start_i + dur_i] += 0.34 * np.sin(phase) * np.exp(-26.0 * bt)
        else:
            # Crisp backbeat transient (deterministic high-frequency burst)
            burst = (
                np.sin(2.0 * np.pi * 220.0 * bt) * 0.4
                + np.sin(2.0 * np.pi * 1850.0 * bt) * 0.3
                + np.sin(2.0 * np.pi * 3420.0 * bt) * 0.3
            )
            mix[start_i : start_i + dur_i] += 0.24 * burst * np.exp(-32.0 * bt)

        # Swung or straight off-beat ride/hat tick
        off_i = int((start_s + beat_sec * scenario.swing_ratio) * sr)
        hat_dur = min(int(0.04 * sr), n_samples - off_i)
        if hat_dur > 0:
            ht = np.arange(hat_dur, dtype=np.float64) / sr
            hat = np.sin(2.0 * np.pi * 5400.0 * ht) + 0.6 * np.sin(2.0 * np.pi * 7200.0 * ht)
            mix[off_i : off_i + hat_dur] += 0.08 * hat * np.exp(-55.0 * ht)

    # 2) Bass + harmonic chord pad per bar
    for bar_idx, sym in enumerate(scenario.bar_chords):
        _, _, voicing = parse_chord_symbol(sym)
        s_i = int(bar_idx * bar_sec * sr)
        e_i = min(n_samples, int((bar_idx + 1) * bar_sec * sr))
        seg_len = e_i - s_i
        if seg_len <= 0:
            continue
        lt = np.arange(seg_len, dtype=np.float64) / sr
        env = np.minimum(1.0, lt / 0.025) * np.exp(-0.45 * lt)

        # Strong bass root note (octave 2/3)
        bass_hz = _midi_to_hz(voicing[0])
        mix[s_i:e_i] += 0.28 * (
            np.sin(2.0 * np.pi * bass_hz * lt) + 0.35 * np.sin(2.0 * np.pi * 2.0 * bass_hz * lt)
        ) * env

        # Upper chord tones
        chord_gain = 0.16 / max(1, len(voicing) - 1)
        for midi in voicing[1:]:
            hz = _midi_to_hz(midi)
            mix[s_i:e_i] += chord_gain * (
                np.sin(2.0 * np.pi * hz * lt) + 0.22 * np.sin(2.0 * np.pi * 2.0 * hz * lt)
            ) * env

        # 3) Optional expressive lead vocal melody with vibrato (when scenario.has_vocals)
        if scenario.has_vocals:
            # Sing chord 3rd/5th/octave in expressive vocal register (G4..D5)
            mel_midi = voicing[-1] + 5 if voicing[-1] < 67 else voicing[-1]
            mel_hz = _midi_to_hz(mel_midi)
            # 38-cent sinusoidal vibrato at scenario.vibrato_hz
            vib_ratio = 2.0 ** ((0.38 * np.sin(2.0 * np.pi * scenario.vibrato_hz * lt)) / 12.0)
            inst_phase = 2.0 * np.pi * np.cumsum(mel_hz * vib_ratio) / sr
            v_env = np.minimum(1.0, lt / 0.06) * np.minimum(1.0, np.maximum(0.0, (bar_sec - 0.12 - lt) / 0.08))
            vocal_sig = (
                0.70 * np.sin(inst_phase)
                + 0.20 * np.sin(2.0 * inst_phase)
                + 0.10 * np.sin(3.0 * inst_phase)
            )
            mix[s_i:e_i] += 0.26 * vocal_sig * v_env

    peak = float(np.max(np.abs(mix)))
    if peak > 1e-6:
        mix = (mix / peak) * 0.88
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(output_wav), mix.astype(np.float32), sr, subtype="PCM_16")
    return round(total_sec, 2)


def _chord_root_accuracy(gt_chords: tuple[str, ...], detected_roots: list[str]) -> float:
    if not gt_chords or not detected_roots:
        return 0.0
    hits = 0
    for idx, gt_sym in enumerate(gt_chords):
        gt_root, _, _ = parse_chord_symbol(gt_sym)
        gt_pc = TONIC_TO_PC.get(gt_root, -1)
        det_idx = min(idx, len(detected_roots) - 1)
        det_pc = TONIC_TO_PC.get(detected_roots[det_idx], -2)
        if gt_pc == det_pc:
            hits += 1
    return round(hits / len(gt_chords), 3)


def run_laptop_benchmark(
    scenarios: tuple[BenchmarkScenario, ...] = DEFAULT_BENCHMARK_SCENARIOS,
) -> LaptopBenchmarkReport:
    """Run all benchmark scenarios sequentially and collect latency, memory, and accuracy stats."""
    mir_runner = LocalPythonMIRRunner()
    llm = GroundedTemplateProvider("benchmark_local")
    results: list[TrackBenchmarkResult] = []

    with tempfile.TemporaryDirectory(prefix="mv_bench_") as tmp:
        tmp_root = Path(tmp)
        for sc in scenarios:
            gc.collect()
            tracemalloc.start()

            ws_root = tmp_root / sc.id
            ws_root.mkdir(parents=True, exist_ok=True)
            wav_path = ws_root / f"{sc.id}.wav"
            audio_dur = synthesize_benchmark_track(sc, wav_path)
            profile = default_profile_registry.get(sc.profile_id)

            t0 = time.perf_counter()
            ir = mir_runner.extract(wav_path, sc.title, profile, ws_root)
            t_mir = time.perf_counter() - t0

            t1 = time.perf_counter()
            default_analyzer_registry.run_all(ir, profile)
            t_theory = time.perf_counter() - t1

            t2 = time.perf_counter()
            for fmt in ("western", "jianpu", "guitar_tab", "dual_western_jianpu"):
                render_sheet_music(ir, fmt)  # type: ignore[arg-type]
            t_sheet = time.perf_counter() - t2

            t3 = time.perf_counter()
            essay_md = asyncio.run(llm.generate_essay(ir, profile, depth="intermediate"))
            hydrated = validate_and_hydrate_essay(
                essay_md,
                ir,
                project_id=sc.id,
                depth="intermediate",
                provider="benchmark_local",
                excerpt_format="jianpu",
            )
            t_essay = time.perf_counter() - t3

            t4 = time.perf_counter()
            draft = build_initial_storyboard(ir, profile)
            val_report = validate_storyboard(draft, ir)
            qa = asyncio.run(
                llm.answer_draft_qa(
                    ir,
                    anchor_measure=1,
                    question=f"Compare original chord against {sc.alt_qa_chord}",
                    alternative_chord=sc.alt_qa_chord,
                )
            )
            synthesize_qa_comparison_audio(ir, qa, ws_root / "qa_audio")
            t_story = time.perf_counter() - t4

            _, peak_heap_bytes = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            peak_rss = _get_peak_rss_mb()

            # Compute accuracy metrics against ground truth
            gt_tonic_pc = TONIC_TO_PC.get(sc.key_tonic, 0)
            det_tonic_pc = TONIC_TO_PC.get(ir.metadata.global_key.tonic, -1)
            # Treat relative major/minor or exact tonic match carefully: report exact tonic pc match
            tonic_match = gt_tonic_pc == det_tonic_pc

            # Allow octave-equivalent BPM check (report raw error directly for honesty)
            bpm_err = round(abs(ir.metadata.bpm_global - sc.bpm), 2)
            det_roots = [c.root for c in ir.harmony]
            root_acc = _chord_root_accuracy(sc.bar_chords, det_roots)
            det_vib = (
                ir.vocal_analysis.overall_summary.vibrato_avg_rate_hz
                if ir.vocal_analysis.present and ir.vocal_analysis.overall_summary
                else None
            )

            total_sec = t_mir + t_theory + t_sheet + t_essay + t_story
            results.append(
                TrackBenchmarkResult(
                    scenario_id=sc.id,
                    title=sc.title,
                    profile_id=sc.profile_id,
                    audio_duration_sec=audio_dur,
                    timings=StageTimings(
                        mir_sec=round(t_mir, 3),
                        theory_sec=round(t_theory, 3),
                        sheet_music_sec=round(t_sheet, 3),
                        essay_sec=round(t_essay, 3),
                        storyboard_and_qa_sec=round(t_story, 3),
                        total_sec=round(total_sec, 3),
                    ),
                    peak_python_heap_mb=round(peak_heap_bytes / (1024.0 * 1024.0), 2),
                    peak_rss_mb=peak_rss,
                    accuracy=AccuracyMetrics(
                        gt_bpm=sc.bpm,
                        detected_bpm=round(ir.metadata.bpm_global, 2),
                        bpm_error=bpm_err,
                        gt_key=f"{sc.key_tonic} {sc.key_mode}",
                        detected_key=ir.metadata.global_key.label,
                        key_tonic_match=tonic_match,
                        chord_root_accuracy=root_acc,
                        gt_has_vocals=sc.has_vocals,
                        detected_has_vocals=ir.vocal_analysis.present,
                        vocal_detection_correct=(ir.vocal_analysis.present == sc.has_vocals),
                        detected_vibrato_hz=det_vib,
                        essay_invalid_citations=hydrated.validation.invalid_count,
                        storyboard_valid=val_report.valid,
                        findings_count=len(ir.theory_findings),
                    ),
                )
            )
            gc.collect()

    max_rss = max((r.peak_rss_mb for r in results), default=0.0)
    return LaptopBenchmarkReport(
        platform=f"{platform.system()} {platform.release()} ({platform.machine()})",
        python_version=platform.python_version(),
        ram_budget_gb=4.0,
        max_peak_rss_mb=round(max_rss, 2),
        within_laptop_ram_budget=(max_rss <= 4096.0),
        results=results,
    )


def render_benchmark_markdown(report: LaptopBenchmarkReport) -> str:
    """Format a LaptopBenchmarkReport into a clean Markdown summary table."""
    lines = [
        "# Music Vibe — Laptop Benchmark & Accuracy Report",
        "",
        f"- **Platform**: `{report.platform}`",
        f"- **Python**: `{report.python_version}`",
        (
            f"- **Peak Process RSS**: `{report.max_peak_rss_mb:.1f} MiB` "
            f"(Laptop Budget ≤ `{report.ram_budget_gb:.1f} GiB` — "
            f"{'PASS' if report.within_laptop_ram_budget else 'EXCEEDED'})"
        ),
        "",
        "## Stage Runtime & Memory Profile",
        "",
        "| Scenario | Profile | Audio | MIR | Theory | 4x Sheet SVG | Essay + Excerpts | Storyboard + A/B Synth | Total | Peak Heap | Peak RSS |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for r in report.results:
        t = r.timings
        lines.append(
            f"| {r.title} | `{r.profile_id}` | {r.audio_duration_sec:.1f}s | "
            f"{t.mir_sec:.2f}s | {t.theory_sec:.3f}s | {t.sheet_music_sec:.2f}s | "
            f"{t.essay_sec:.2f}s | {t.storyboard_and_qa_sec:.2f}s | **{t.total_sec:.2f}s** | "
            f"{r.peak_python_heap_mb:.1f} MiB | {r.peak_rss_mb:.1f} MiB |"
        )

    lines.extend(
        [
            "",
            "## Musical & Grounding Accuracy",
            "",
            "| Scenario | BPM (Det / GT) | Key (Det / GT) | Chord Root Acc | Vocals | Vibrato | Invalid Citations | Storyboard OK | Findings |",
            "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
        ]
    )
    for r in report.results:
        a = r.accuracy
        vib = f"{a.detected_vibrato_hz:.2f} Hz" if a.detected_vibrato_hz is not None else "—"
        voc = "PASS" if a.vocal_detection_correct else f"MISMATCH ({a.detected_has_vocals})"
        key_mark = "✓" if a.key_tonic_match else "✗"
        lines.append(
            f"| {r.title} | {a.detected_bpm:.1f} / {a.gt_bpm:.1f} | "
            f"{a.detected_key} / {a.gt_key} ({key_mark}) | "
            f"{round(a.chord_root_accuracy * 100)}% | {voc} | {vib} | "
            f"{a.essay_invalid_citations} | {'PASS' if a.storyboard_valid else 'WARN'} | {a.findings_count} |"
        )

    lines.append("")
    return "\n".join(lines)
