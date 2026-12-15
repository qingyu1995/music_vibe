"""Laptop RAM, stage runtime, and MIR/theory accuracy benchmark harness for Music Vibe."""

from __future__ import annotations

import asyncio
import gc
import itertools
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

from music_vibe.bench.annotations import ChordAnnotation, ReferenceAnnotation, evaluate_ir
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
    # Meter + anacrusis ground truth. A bar string may hold several chords split evenly over
    # its beats ("D A/C#" = 2 beats each in 4/4); "N" = no chord.
    beats_per_bar: int = 4
    pickup_beats: int = 0
    pickup_chord: str = "N"
    # Key changes as (bar index from 0, tonic, mode); bar 0 implicitly uses key_tonic/key_mode
    key_changes: tuple[tuple[int, str, str], ...] = ()
    # Per-tone level of the upper chord voicing. None = legacy mix (0.16 shared across tones,
    # bass-heavy) kept for the historical genre scenarios; timeline/harmony scenarios use a
    # realistic comp level so 7ths, extensions and inversions are audible above the bass.
    comp_level: float | None = 0.085

    def chord_segments(self) -> list[tuple[float, float, str]]:
        """Ground-truth (start_sec, end_sec, symbol) chord segments incl. the pickup."""
        beat_sec = 60.0 / self.bpm
        segs: list[tuple[float, float, str]] = []
        t = 0.0
        if self.pickup_beats:
            segs.append((0.0, self.pickup_beats * beat_sec, self.pickup_chord))
            t = self.pickup_beats * beat_sec
        for bar in self.bar_chords:
            parts = bar.split()
            per = self.beats_per_bar / len(parts)
            for sym in parts:
                end = t + per * beat_sec
                if segs and segs[-1][2] == sym:
                    segs[-1] = (segs[-1][0], end, sym)
                else:
                    segs.append((t, end, sym))
                t = end
        return [(round(a, 4), round(b, 4), c) for a, b, c in segs]

    def total_beats(self) -> int:
        return self.pickup_beats + self.beats_per_bar * len(self.bar_chords)

    def beat_times(self) -> list[tuple[float, int]]:
        """Ground-truth (time, position-in-bar) beats; position 1 = downbeat."""
        beat_sec = 60.0 / self.bpm
        out: list[tuple[float, int]] = []
        for b in range(self.total_beats()):
            if b < self.pickup_beats:
                pos = self.beats_per_bar - self.pickup_beats + b + 1
            else:
                pos = (b - self.pickup_beats) % self.beats_per_bar + 1
            out.append((round(b * beat_sec, 4), pos))
        return out

    def key_regions_gt(self) -> list[tuple[float, float, str]]:
        beat_sec = 60.0 / self.bpm
        bar_sec = beat_sec * self.beats_per_bar
        offset = self.pickup_beats * beat_sec
        total = offset + bar_sec * len(self.bar_chords)
        changes = [(0, self.key_tonic, self.key_mode), *self.key_changes]
        regions: list[tuple[float, float, str]] = []
        for i, (bar, tonic, mode) in enumerate(changes):
            start = 0.0 if i == 0 else offset + bar * bar_sec
            end = offset + changes[i + 1][0] * bar_sec if i + 1 < len(changes) else total
            regions.append((round(start, 4), round(end, 4), f"{tonic} {mode}"))
        return regions


GENRE_BENCHMARK_SCENARIOS: tuple[BenchmarkScenario, ...] = (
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
        comp_level=None,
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
        comp_level=None,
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
        comp_level=None,
    ),
)

# Timeline & harmony fact scenarios: meter, pickup, beat-level chords, slash basses, key change
TIMELINE_HARMONY_SCENARIOS: tuple[BenchmarkScenario, ...] = (
    BenchmarkScenario(
        id="pop_two_chords_per_bar",
        title="Pop Two Chords per Bar + Slash Bass (D Major · 100 BPM)",
        profile_id="modern_pop",
        bpm=100.0,
        key_tonic="D",
        key_mode="major",
        bar_chords=("D A/C#", "Bm G", "D A", "G A", "D A/C#", "Bm G", "Em A", "D"),
        has_vocals=False,
        alt_qa_chord="F",
    ),
    BenchmarkScenario(
        id="waltz_three_four",
        title="Waltz in 3/4 (F Major · 138 BPM)",
        profile_id="modern_pop",
        bpm=138.0,
        key_tonic="F",
        key_mode="major",
        bar_chords=("F", "F", "C7", "C7", "C7", "C7", "F", "F", "Bb", "Bb", "F", "F", "C7", "C7", "F", "F"),
        has_vocals=False,
        beats_per_bar=3,
        alt_qa_chord="Dm",
    ),
    BenchmarkScenario(
        id="ballad_pickup",
        title="Ballad with 1-Beat Pickup (G Major · 96 BPM)",
        profile_id="modern_pop",
        bpm=96.0,
        key_tonic="G",
        key_mode="major",
        bar_chords=("G", "C", "D", "G", "Em", "C", "D", "G"),
        has_vocals=True,
        pickup_beats=1,
        pickup_chord="N",
        alt_qa_chord="Am",
    ),
    BenchmarkScenario(
        id="modulation_secondary_dominants",
        title="Secondary Dominants + Final Chorus Up a Step (C → D Major · 120 BPM)",
        profile_id="modern_pop",
        bpm=120.0,
        key_tonic="C",
        key_mode="major",
        bar_chords=(
            "C", "A7", "Dm", "G7", "C", "D7", "G", "G7",
            "C", "Am", "F", "G", "C", "Am", "Dm G7", "A7",
            "D", "Bm", "G", "A", "D", "Bm", "Em A7", "D",
        ),
        has_vocals=False,
        key_changes=((16, "D", "major"),),
        alt_qa_chord="Fm",
    ),
)

DEFAULT_BENCHMARK_SCENARIOS: tuple[BenchmarkScenario, ...] = (
    GENRE_BENCHMARK_SCENARIOS + TIMELINE_HARMONY_SCENARIOS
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
    # mir_eval duration-weighted chord metrics (None when mir_eval is not installed)
    chord_majmin: float | None = None
    chord_majmin_inv: float | None = None
    chord_sevenths: float | None = None
    beat_f_measure: float | None = None
    downbeat_f_measure: float | None = None
    gt_beats_per_bar: int = 4
    detected_beats_per_bar: int = 4
    gt_pickup_beats: int = 0
    detected_pickup_beats: int = 0
    key_weighted_score: float | None = None
    key_region_accuracy: float | None = None
    detected_key_regions: str = ""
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
    """Synthesize a realistic multi-layered track with exact ground-truth BPM, chords, and vocals.

    Supports any beats-per-bar, an anacrusis (pickup beats played by a lone melody note with
    no drums), several chords per bar and slash-chord basses, so meter, downbeat and beat-level
    harmony estimates can be scored against exact ground truth.
    """
    beat_sec = 60.0 / scenario.bpm
    bpb = scenario.beats_per_bar
    total_sec = beat_sec * scenario.total_beats()
    n_samples = round(total_sec * sr)
    mix = np.zeros(n_samples, dtype=np.float64)

    # 1) Percussive layer: kick on the downbeat (and beat 3 in 4/4), backbeat on the others
    for b_time, pos in scenario.beat_times():
        if b_time < scenario.pickup_beats * beat_sec - 1e-6:
            continue  # pickup is drum-less (typical sung anacrusis)
        start_i = int(b_time * sr)
        dur_i = min(int(0.09 * sr), n_samples - start_i)
        if dur_i <= 0:
            continue
        bt = np.arange(dur_i, dtype=np.float64) / sr
        is_kick = pos == 1 or (bpb == 4 and pos == 3)
        if is_kick:
            # Kick impulse sweeping 115 Hz -> 48 Hz (downbeat accented)
            freq_env = 48.0 + 67.0 * np.exp(-38.0 * bt)
            phase = 2.0 * np.pi * np.cumsum(freq_env) / sr
            gain = 0.40 if pos == 1 else 0.26
            mix[start_i : start_i + dur_i] += gain * np.sin(phase) * np.exp(-26.0 * bt)
        else:
            # Crisp backbeat transient (deterministic high-frequency burst)
            burst = (
                np.sin(2.0 * np.pi * 220.0 * bt) * 0.4
                + np.sin(2.0 * np.pi * 1850.0 * bt) * 0.3
                + np.sin(2.0 * np.pi * 3420.0 * bt) * 0.3
            )
            gain = 0.24 if bpb == 4 else 0.14
            mix[start_i : start_i + dur_i] += gain * burst * np.exp(-32.0 * bt)

        # Swung or straight off-beat ride/hat tick
        off_i = int((b_time + beat_sec * scenario.swing_ratio) * sr)
        hat_dur = min(int(0.04 * sr), n_samples - off_i)
        if hat_dur > 0:
            ht = np.arange(hat_dur, dtype=np.float64) / sr
            hat = np.sin(2.0 * np.pi * 5400.0 * ht) + 0.6 * np.sin(2.0 * np.pi * 7200.0 * ht)
            mix[off_i : off_i + hat_dur] += 0.08 * hat * np.exp(-55.0 * ht)

    # 2) Bass + harmonic chord pad per chord segment (bass re-attacks on every downbeat)
    pickup_sec = scenario.pickup_beats * beat_sec
    bar_sec = beat_sec * bpb
    for seg_start, seg_end, sym in scenario.chord_segments():
        if sym == "N":
            continue
        _, _, voicing = parse_chord_symbol(sym)
        # Split the segment at barlines so the bass re-articulates on each downbeat
        cuts = [seg_start]
        k = int(np.ceil((seg_start - pickup_sec) / bar_sec + 1e-6))
        while pickup_sec + k * bar_sec < seg_end - 1e-6:
            cut = pickup_sec + k * bar_sec
            if cut > seg_start + 1e-6:
                cuts.append(cut)
            k += 1
        cuts.append(seg_end)
        for a, b in itertools.pairwise(cuts):
            s_i, e_i = int(a * sr), min(n_samples, int(b * sr))
            seg_len = e_i - s_i
            if seg_len <= 0:
                continue
            lt = np.arange(seg_len, dtype=np.float64) / sr
            env = np.minimum(1.0, lt / 0.025) * np.exp(-0.45 * lt)

            # Strong bass note (slash-chord bass when given; octave 2/3)
            bass_hz = _midi_to_hz(voicing[0])
            bass_gain = 0.28 if scenario.comp_level is None else 0.22
            mix[s_i:e_i] += bass_gain * (
                np.sin(2.0 * np.pi * bass_hz * lt) + 0.35 * np.sin(2.0 * np.pi * 2.0 * bass_hz * lt)
            ) * env

            # Upper chord tones
            if scenario.comp_level is None:
                chord_gain = 0.16 / max(1, len(voicing) - 1)
            else:
                chord_gain = scenario.comp_level
            for midi in voicing[1:]:
                hz = _midi_to_hz(midi)
                mix[s_i:e_i] += chord_gain * (
                    np.sin(2.0 * np.pi * hz * lt) + 0.22 * np.sin(2.0 * np.pi * 2.0 * hz * lt)
                ) * env

    # 3) Optional expressive lead vocal melody with vibrato (when scenario.has_vocals)
    if scenario.has_vocals:
        segs = scenario.chord_segments()
        for idx, (seg_start, seg_end, sym) in enumerate(segs):
            # Pickup "N" bar sings the 5th of the following chord as an anacrusis
            ref_sym = sym if sym != "N" else (segs[idx + 1][2] if idx + 1 < len(segs) else "C")
            _, _, voicing = parse_chord_symbol(ref_sym)
            s_i, e_i = int(seg_start * sr), min(n_samples, int(seg_end * sr))
            seg_len = e_i - s_i
            if seg_len <= 0:
                continue
            lt = np.arange(seg_len, dtype=np.float64) / sr
            dur = seg_end - seg_start
            # Sing chord 3rd/5th/octave in expressive vocal register (G4..D5)
            mel_midi = voicing[-1] + 5 if voicing[-1] < 67 else voicing[-1]
            mel_hz = _midi_to_hz(mel_midi)
            # 38-cent sinusoidal vibrato at scenario.vibrato_hz
            vib_ratio = 2.0 ** ((0.38 * np.sin(2.0 * np.pi * scenario.vibrato_hz * lt)) / 12.0)
            inst_phase = 2.0 * np.pi * np.cumsum(mel_hz * vib_ratio) / sr
            v_env = np.minimum(1.0, lt / 0.06) * np.minimum(1.0, np.maximum(0.0, (dur - 0.12 - lt) / 0.08))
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


def scenario_reference(scenario: BenchmarkScenario) -> ReferenceAnnotation:
    """Exact ground-truth annotation for a synthetic scenario (same format as real-audio refs)."""
    beats = scenario.beat_times()
    return ReferenceAnnotation(
        chords=ChordAnnotation.from_segments(scenario.chord_segments()),
        beats=np.array([t for t, _ in beats]),
        downbeats=np.array([t for t, p in beats if p == 1]),
        beats_per_bar=scenario.beats_per_bar,
        pickup_beats=scenario.pickup_beats,
        global_key=f"{scenario.key_tonic} {scenario.key_mode}",
        key_regions=scenario.key_regions_gt() if scenario.key_changes else [],
    )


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
            ref_metrics = evaluate_ir(ir, scenario_reference(sc))
            root_acc = float(ref_metrics.get("chord_root_overlap") or 0.0)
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
                        chord_majmin=ref_metrics.get("chord_majmin"),  # type: ignore[arg-type]
                        chord_majmin_inv=ref_metrics.get("chord_majmin_inv"),  # type: ignore[arg-type]
                        chord_sevenths=ref_metrics.get("chord_sevenths"),  # type: ignore[arg-type]
                        beat_f_measure=ref_metrics.get("beat_f_measure"),  # type: ignore[arg-type]
                        downbeat_f_measure=ref_metrics.get("downbeat_f_measure"),  # type: ignore[arg-type]
                        gt_beats_per_bar=sc.beats_per_bar,
                        detected_beats_per_bar=ir.timeline.beats_per_bar,
                        gt_pickup_beats=sc.pickup_beats,
                        detected_pickup_beats=ir.timeline.pickup_beats,
                        key_weighted_score=ref_metrics.get("key_weighted_score"),  # type: ignore[arg-type]
                        key_region_accuracy=ref_metrics.get("key_region_accuracy"),  # type: ignore[arg-type]
                        detected_key_regions=str(ref_metrics.get("key_regions_detected") or ""),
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

    lines.extend(
        [
            "",
            "## Timeline & Harmony Facts (mir_eval, duration-weighted)",
            "",
            ("Chord metrics follow MIREX conventions (`majmin_inv` also requires the correct bass / inversion). "
            "Beat/downbeat use F-measure (±70 ms). Key uses the MIREX weighted score; key-region accuracy is "
            "the fraction of time whose detected *local* key matches the reference."),
            "",
            "| Scenario | Meter (Det / GT) | Pickup (Det / GT) | Beat F | Downbeat F | Root | MajMin | MajMin+Inv | Sevenths | Key Score | Key Regions |",
            "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
        ]
    )

    def pct(v: float | None) -> str:
        return "—" if v is None else f"{round(v * 100)}%"

    def num(v: float | None) -> str:
        return "—" if v is None else f"{v:.2f}"

    for r in report.results:
        a = r.accuracy
        meter_mark = "✓" if a.detected_beats_per_bar == a.gt_beats_per_bar else "✗"
        pickup_mark = "✓" if a.detected_pickup_beats == a.gt_pickup_beats else "✗"
        regions = (
            f"{pct(a.key_region_accuracy)} ({a.detected_key_regions})"
            if a.key_region_accuracy is not None
            else "—"
        )
        lines.append(
            f"| {r.title} | {a.detected_beats_per_bar}/4 / {a.gt_beats_per_bar}/4 ({meter_mark}) | "
            f"{a.detected_pickup_beats} / {a.gt_pickup_beats} ({pickup_mark}) | "
            f"{num(a.beat_f_measure)} | {num(a.downbeat_f_measure)} | {pct(a.chord_root_accuracy)} | "
            f"{pct(a.chord_majmin)} | {pct(a.chord_majmin_inv)} | {pct(a.chord_sevenths)} | "
            f"{num(a.key_weighted_score)} | {regions} |"
        )

    lines.append("")
    return "\n".join(lines)
