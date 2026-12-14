"""Single-command laptop CLI launcher (`music-vibe start`, `profiles`, `mcp`)."""

from __future__ import annotations

import shutil
import signal
import subprocess
import sys
from pathlib import Path

import click
import uvicorn

from music_vibe import __version__
from music_vibe.config import get_settings
from music_vibe.mcp.server import main as run_mcp_main
from music_vibe.profiles import default_profile_registry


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
@click.option("--backend-only", is_flag=True, help="Start only the FastAPI backend + embedded worker.")
@click.option("--reload", is_flag=True, help="Enable auto-reload for backend development.")
def start(host: str | None, port: int | None, backend_only: bool, reload: bool) -> None:
    """Launch Music Vibe locally with a single command (SQLite + embedded worker + Web UI)."""
    settings = get_settings()
    bind_host = host or settings.host
    bind_port = port or settings.port

    frontend_proc: subprocess.Popen[bytes] | None = None
    if not backend_only:
        frontend_dir = _find_frontend_dir()
        pkg_mgr = shutil.which("pnpm") or shutil.which("npm")
        if frontend_dir and pkg_mgr:
            click.echo(f"Starting Web UI from {frontend_dir} via {Path(pkg_mgr).name}...")
            cmd = [pkg_mgr, "run", "dev"]
            frontend_proc = subprocess.Popen(cmd, cwd=str(frontend_dir))
        else:
            click.echo("Frontend not found or pnpm/npm unavailable; starting backend only.")

    def _cleanup(_signum: int, _frame: object) -> None:
        if frontend_proc and frontend_proc.poll() is None:
            frontend_proc.terminate()
        sys.exit(0)

    signal.signal(signal.SIGINT, _cleanup)
    signal.signal(signal.SIGTERM, _cleanup)

    click.echo(f"Music Vibe API running at http://{bind_host}:{bind_port} (data: {settings.data_dir})")
    try:
        uvicorn.run(
            "music_vibe.api.app:app",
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
    for p in default_profile_registry.list_profiles():
        click.echo(
            f"- {p.id:12s} | {p.display_name} | grid={p.quantize_grid} "
            f"| vocal={p.vocal_analysis_mode} | default={p.default_notation}"
        )


@main.command()
def mcp() -> None:
    """Run the local stdio MCP server for Antigravity Plugin integration."""
    run_mcp_main()


@main.command()
@click.option("--markdown-out", type=click.Path(path_type=Path), default=None, help="Optional path to save Markdown report.")
@click.option("--json-out", type=click.Path(path_type=Path), default=None, help="Optional path to save JSON report.")
def benchmark(markdown_out: Path | None, json_out: Path | None) -> None:
    """Profile laptop RAM, stage latency, and Pop/Jazz/R&B musical accuracy."""
    from music_vibe.bench import render_benchmark_markdown, run_laptop_benchmark

    click.echo("Running Music Vibe sequential laptop benchmark (Pop, Jazz, R&B/Neo-Soul)...")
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


if __name__ == "__main__":
    main()
