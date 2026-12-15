"""Single-command laptop CLI launcher (`music-vibe start`, `profiles`, `mcp`)."""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
from pathlib import Path

import click

from music_vibe import __version__


def _step_log(message: str) -> None:
    """Print an immediately flushed startup log line so users see live progress."""
    click.echo(f"[music-vibe] {message}")
    sys.stdout.flush()


def _find_frontend_dir() -> Path | None:
    """Locate the sibling frontend/ directory relative to repo root or CWD."""
    candidates = [
        Path.cwd() / "frontend",
        Path.cwd().parent / "frontend",
        Path(__file__).resolve().parents[3] / "frontend",
    ]
    for path in candidates:
        if (path / "package.json").exists():
            return path
    return None


@click.group()
@click.version_option(__version__, prog_name="music-vibe")
def main() -> None:
    """Music Vibe — Laptop-first automatic music theory & vocal analysis CLI."""


@main.command()
@click.option("--host", default=None, help="Backend bind host (default: 127.0.0.1).")
@click.option("--port", default=None, type=int, help="Backend port (default: 8000).")
@click.option("--language", type=click.Choice(["en", "zh"]), default=None, help="Default output language (en or zh).")
@click.option("--backend-only", is_flag=True, help="Start only the FastAPI backend + embedded worker.")
@click.option("--reload", is_flag=True, help="Enable auto-reload for backend development.")
def start(
    host: str | None,
    port: int | None,
    language: str | None,
    backend_only: bool,
    reload: bool,
) -> None:
    """Launch Music Vibe locally with a single command (SQLite + embedded worker + Web UI)."""
    _step_log(f"Starting Music Vibe v{__version__}...")
    _step_log("[1/4] Loading configuration...")

    if host:
        os.environ["MUSIC_VIBE_HOST"] = host
    if port is not None:
        os.environ["MUSIC_VIBE_PORT"] = str(port)
    if language:
        os.environ["MUSIC_VIBE_LANGUAGE"] = language
    os.environ["MUSIC_VIBE_CLI_START"] = "1"

    from music_vibe.config import get_settings

    settings = get_settings()
    bind_host = host or settings.host
    bind_port = port or settings.port
    _step_log(
        f"Configuration loaded (API: http://{bind_host}:{bind_port}, data: {settings.data_dir}, "
        f"ai_mode: {settings.ai_mode}, language: {settings.language})"
    )

    frontend_proc: subprocess.Popen[bytes] | None = None
    if not backend_only:
        frontend_dir = _find_frontend_dir()
        pkg_mgr = shutil.which("pnpm") or shutil.which("npm")
        if frontend_dir and pkg_mgr:
            _step_log(
                f"[2/4] Starting Web UI from {frontend_dir} via {Path(pkg_mgr).name} ({settings.frontend_url})..."
            )
            cmd = [pkg_mgr, "run", "dev"]
            frontend_proc = subprocess.Popen(cmd, cwd=str(frontend_dir))
        else:
            _step_log("[2/4] Frontend not found or pnpm/npm unavailable; starting backend only.")
    else:
        _step_log("[2/4] Web UI skipped (--backend-only).")

    def _cleanup(_signum: int, _frame: object) -> None:
        if frontend_proc and frontend_proc.poll() is None:
            frontend_proc.terminate()
        sys.exit(0)

    signal.signal(signal.SIGINT, _cleanup)
    signal.signal(signal.SIGTERM, _cleanup)

    _step_log("[3/4] Initializing backend server (importing FastAPI, MIR, notation, and theory engines)...")
    import uvicorn

    app_target: object = "music_vibe.api.app:app"
    if not reload:
        from music_vibe.api.app import app as fastapi_app

        app_target = fastapi_app

    _step_log(f"[4/4] Launching Uvicorn ASGI server at http://{bind_host}:{bind_port}...")
    try:
        uvicorn.run(
            app_target,  # type: ignore[arg-type]
            host=bind_host,
            port=bind_port,
            reload=reload,
        )
    finally:
        if frontend_proc and frontend_proc.poll() is None:
            frontend_proc.terminate()


@main.command()
def profiles() -> None:
    """List registered genre profiles."""
    from music_vibe.profiles import default_profile_registry

    for p in default_profile_registry.list_profiles():
        click.echo(
            f"- {p.id:12s} | {p.display_name} | grid={p.quantize_grid} "
            f"| vocal={p.vocal_analysis_mode} | default={p.default_notation}"
        )


@main.command()
def mcp() -> None:
    """Run the local stdio MCP server for Antigravity Plugin integration."""
    from music_vibe.mcp.server import main as run_mcp_main

    run_mcp_main()


@main.command()
@click.option("--markdown-out", type=click.Path(path_type=Path), default=None, help="Optional path to save Markdown report.")
@click.option("--json-out", type=click.Path(path_type=Path), default=None, help="Optional path to save JSON report.")
def benchmark(markdown_out: Path | None, json_out: Path | None) -> None:
    """Profile laptop RAM, stage latency, and Pop/Jazz/R&B musical accuracy."""
    from music_vibe.bench import render_benchmark_markdown, run_laptop_benchmark

    click.echo("Running Music Vibe sequential laptop benchmark (genre + timeline & harmony scenarios)...")
    report = run_laptop_benchmark()
    md = render_benchmark_markdown(report)
    click.echo(md)
    if markdown_out is not None:
        markdown_out.parent.mkdir(parents=True, exist_ok=True)
        markdown_out.write_text(md, encoding="utf-8")
        click.echo(f"Saved Markdown benchmark report to {markdown_out}")
    if json_out is not None:
        json_out.parent.mkdir(parents=True, exist_ok=True)
        json_out.write_text(report.model_dump_json(indent=2), encoding="utf-8")
        click.echo(f"Saved JSON benchmark report to {json_out}")


@main.command()
@click.argument("input_path", type=click.Path(exists=True, path_type=Path))
@click.option("--audio", "audio_path", type=click.Path(exists=True, path_type=Path), default=None, help="Optional paired audio file when INPUT_PATH is a MusicXML/MIDI score.")
@click.option("--score", "score_path", type=click.Path(exists=True, path_type=Path), default=None, help="Optional paired MusicXML/MXL/MIDI score when INPUT_PATH is an audio file.")
@click.option("--profile", "profile_id", default="modern_pop", show_default=True, help="Genre profile id.")
@click.option("--title", default=None, help="Track title (defaults to filename stem).")
@click.option("--output-dir", type=click.Path(path_type=Path), default=None, help="Directory to save analysis.json and MIR artifacts.")
def analyze(
    input_path: Path,
    audio_path: Path | None,
    score_path: Path | None,
    profile_id: str,
    title: str | None,
    output_dir: Path | None,
) -> None:
    """Analyze an audio recording or MusicXML/MXL/MIDI score (or both paired) into Canonical IR."""
    import tempfile

    from music_vibe.mir import LocalPythonMIRRunner, extract_symbolic_ir, is_symbolic_file
    from music_vibe.profiles import default_profile_registry
    from music_vibe.theory import default_analyzer_registry

    if is_symbolic_file(input_path):
        resolved_score: Path | None = score_path or input_path
        resolved_audio: Path | None = audio_path
    else:
        resolved_score = score_path
        resolved_audio = audio_path or input_path

    profile = default_profile_registry.get(profile_id)
    track_title = title or input_path.stem

    def run_in(work_dir: Path) -> None:
        if resolved_score is not None:
            ir = extract_symbolic_ir(
                resolved_score,
                track_title,
                profile,
                work_dir,
                audio_path=resolved_audio,
            )
        else:
            assert resolved_audio is not None
            ir = LocalPythonMIRRunner().extract(resolved_audio, track_title, profile, work_dir)
        default_analyzer_registry.run_all(ir, profile)
        if output_dir is not None:
            output_dir.mkdir(parents=True, exist_ok=True)
            out_json = output_dir / "analysis.json"
            out_json.write_text(ir.model_dump_json(indent=2), encoding="utf-8")
            click.echo(f"Saved Canonical IR to {out_json}")

        changes = ir.harmonic_events()
        click.echo(f"Title:        {ir.metadata.title}")
        click.echo(f"Source:       {'symbolic + audio' if (resolved_score and resolved_audio) else ('symbolic' if resolved_score else 'audio')}")
        click.echo(f"Key:          {ir.metadata.global_key.label} (conf={ir.metadata.global_key.confidence})")
        click.echo(f"Meter / BPM:  {ir.metadata.time_signature} @ {ir.metadata.bpm_global:.1f} BPM (pickup={ir.timeline.pickup_beats} beats)")
        click.echo(f"Tracks:       {', '.join(f'{t.role}:{t.instrument}({len(t.notes)})' for t in ir.tracks) or 'none'}")
        if ir.key_regions:
            click.echo("Key Regions:  " + " | ".join(f"m.{r.start_measure}-{r.end_measure} {r.label}" for r in ir.key_regions))
        preview = " -> ".join(f"{c.symbol}({c.roman_numeral})" for c in changes[:12])
        click.echo(f"Harmony ({len(changes)}): {preview}" + (" ..." if len(changes) > 12 else ""))
        if ir.arrangement.source != "none":
            arc = " -> ".join(f"{s.section_label}({s.texture}:{s.density_score:.2f})" for s in ir.arrangement.sections)
            click.echo(f"Arrangement:  [{ir.arrangement.source}] roles={', '.join(ir.arrangement.detected_roles)}")
            if arc:
                click.echo(f"Energy Arc:   {arc}")
        if any(s.form_letter for s in ir.sections):
            form_str = " -> ".join(
                f"{s.form_letter}({s.cadence_type})" if s.cadence_type else s.form_letter
                for s in ir.sections
            )
            click.echo(f"Form:         {form_str}")
        if ir.motifs:
            click.echo(f"Motifs:       {', '.join(f'{m.label} x{len(m.occurrences)}' for m in ir.motifs[:3])}")
        click.echo(f"Findings:     {len(ir.theory_findings)}")

    if output_dir is not None:
        output_dir.mkdir(parents=True, exist_ok=True)
        run_in(output_dir)
    else:
        with tempfile.TemporaryDirectory(prefix="mv_analyze_") as tmp:
            run_in(Path(tmp))


@main.command()
@click.option("--audio", "audio_path", type=click.Path(exists=True, path_type=Path), default=None, help="Audio file to analyze.")
@click.option("--score", "score_path", type=click.Path(exists=True, path_type=Path), default=None, help="MusicXML/MXL/MIDI score to analyze (standalone or paired with --audio).")
@click.option("--chords", "chords_lab", type=click.Path(exists=True, path_type=Path), required=True, help="Reference chord .lab (start end label; Harte or lead-sheet symbols).")
@click.option("--beats", "beats_file", type=click.Path(exists=True, path_type=Path), default=None, help="Reference beats (time [position-in-bar]; 1 = downbeat).")
@click.option("--key", "global_key", default=None, help='Reference global key, e.g. "Eb major" or "C:min".')
@click.option("--key-regions", "key_regions_lab", type=click.Path(exists=True, path_type=Path), default=None, help="Reference local-key .lab (start end Eb:maj).")
@click.option("--pickup-beats", type=int, default=None, help="Reference anacrusis length in beats.")
@click.option("--profile", "profile_id", default="modern_pop", show_default=True, help="Genre profile id.")
@click.option("--json-out", type=click.Path(path_type=Path), default=None, help="Optional path to save metrics JSON.")
def evaluate(
    audio_path: Path | None,
    score_path: Path | None,
    chords_lab: Path,
    beats_file: Path | None,
    global_key: str | None,
    key_regions_lab: Path | None,
    pickup_beats: int | None,
    profile_id: str,
    json_out: Path | None,
) -> None:
    """Score timeline & harmony facts on an annotated recording or symbolic score (mir_eval)."""
    import json
    import tempfile

    from music_vibe.bench.annotations import (
        HAVE_MIR_EVAL,
        ReferenceAnnotation,
        evaluate_ir,
        load_beats,
        load_chord_lab,
        load_key_regions,
        parse_key_label,
    )
    from music_vibe.mir import LocalPythonMIRRunner, extract_symbolic_ir
    from music_vibe.profiles import default_profile_registry
    from music_vibe.theory import default_analyzer_registry

    if audio_path is None and score_path is None:
        raise click.UsageError("Provide at least one of --audio or --score.")

    if not HAVE_MIR_EVAL:
        click.echo("mir_eval not installed: only chord-root overlap will be reported (pip install 'music-vibe[eval]').")
    beats = downbeats = None
    bpb = None
    if beats_file is not None:
        beats, downbeats, bpb = load_beats(beats_file)
    ref = ReferenceAnnotation(
        chords=load_chord_lab(chords_lab),
        beats=beats,
        downbeats=downbeats,
        beats_per_bar=bpb,
        pickup_beats=pickup_beats,
        global_key=parse_key_label(global_key) if global_key else None,
        key_regions=load_key_regions(key_regions_lab) if key_regions_lab else [],
    )
    profile = default_profile_registry.get(profile_id)
    with tempfile.TemporaryDirectory(prefix="mv_eval_") as tmp:
        if score_path is not None:
            ir = extract_symbolic_ir(
                score_path,
                score_path.stem,
                profile,
                Path(tmp),
                audio_path=audio_path,
            )
        else:
            assert audio_path is not None
            ir = LocalPythonMIRRunner().extract(audio_path, audio_path.stem, profile, Path(tmp))
        default_analyzer_registry.run_all(ir, profile)
    metrics = evaluate_ir(ir, ref)
    for k, v in metrics.items():
        click.echo(f"{k:28s} {v}")
    if json_out is not None:
        json_out.parent.mkdir(parents=True, exist_ok=True)
        json_out.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
        click.echo(f"Saved metrics to {json_out}")


if __name__ == "__main__":
    main()
