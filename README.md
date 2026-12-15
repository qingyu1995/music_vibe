# Music Vibe

> **Language**: English | [简体中文](README.zh-CN.md)

**Laptop-first automatic music theory & vocal performance analysis studio.**

Music Vibe takes an audio recording (starting with **Modern Pop** and **Jazz**, and built on an expandable plugin registry for additional genres) and produces three synchronized deliverables from one canonical timeline:

- **Multi-Format Sheet Music**: Western staff notation, Numbered Musical Notation (**Jianpu / 简谱**), and **Guitar Tablature (TAB)** with chord diagrams.
- **Grounded Theory & Vocal Essay**: Structured music theory analysis (form, chord progressions, cadences, modal borrowing, jazz `ii–V–I` & chord-scales) plus **Vocal Performance Analysis** (pitch accuracy, vibrato, range, dynamics, expression) whenever vocals are detected.
- **4K Play-Through Analysis Video (with Interactive Draft & Q&A Studio)**: **4K UHD (`3840×2160`)** play-through video featuring scrolling sheet music, a **Recognized Chord Progression Strip**, 5 **Dynamic Focus Visualizers** (melody, chord keyboard/fretboard, groove/tempo, vocals, featured instruments), and **Draft Q&A "What-If" A/B chord comparisons**—reviewed and edited in a human-readable Visual Storyboard UI before rendering.

Read the full architecture and phased roadmap in [docs/DESIGN.md](docs/DESIGN.md), follow the mobile/chat prompt guide in [docs/MOBILE_GUIDE.md](docs/MOBILE_GUIDE.md), view the live Web UI visual tour in [docs/WALKTHROUGH.md](docs/WALKTHROUGH.md), and inspect measured laptop RAM/runtime/accuracy results in [docs/BENCHMARKS.md](docs/BENCHMARKS.md).

---

## Key Highlights

- **Laptop-Lightweight Deployment**: Runs locally with a single command (`music-vibe start`) backed by **SQLite (WAL)**, local workspace storage, and sequential model execution (no mandatory Docker, Postgres, Redis, or Celery cluster).
- **Dual AI Execution Modes**:
  - **Antigravity Plugin Mode (Zero Separate API Keys)**: Ships a native Antigravity plugin (`.agents/plugins/music-vibe/`) and local stdio MCP server (`music-vibe-mcp`) so Antigravity can read verified `analysis.json` and author essays, 4K storyboards, and Q&A comparisons directly inside your workspace.
  - **Standalone Cloud LLM Mode**: Pluggable `LLMProvider` adapters for **Gemini** (`google-genai`) and **Claude** (`anthropic`).
- **Expandable Plugin Architecture**: Register new genres via `GenreProfileRegistry` and composable DAG passes via `AnalyzerRegistry` without touching core pipeline or UI code.
- **Portable Stage Caches (`.mvibe.zip`)**: Download any session's cached stages (`analysis.json`, `overrides.json`, `score.musicxml`, `essay.md`, `storyboard.json`, optional audio) and re-upload later to resume or iterate without re-running audio MIR.

---

## Repository Layout

```text
music_vibe/
├── .agents/plugins/music-vibe/   # Native Antigravity Plugin + local MCP server config
├── backend/                      # FastAPI + SQLite WAL + Sequential Worker + MIR/Theory/LLM/MCP
├── frontend/                     # Next.js 16 + React 19 + Tailwind CSS Studio Web UI
└── docs/DESIGN.md                # Full system & product design document
```

---

## Quick Start (Local Laptop)

### Prerequisites
- Python **3.11+** with [`uv`](https://docs.astral.sh/uv/)
- Node.js **22+** with [`pnpm`](https://pnpm.io/)

### 1. Install Dependencies

```bash
# Backend
cd backend
uv sync --extra dev

# Optional: enable standalone Gemini / Claude SDKs
# uv sync --extra dev --extra llm

# Optional: enable heavy PyTorch MIR backends (Demucs & MuScriptor)
# uv sync --extra dev --extra mir-ml

# Frontend
cd ../frontend
pnpm install
```

### 2. Run Locally (Single Command)

```bash
cd backend
uv run music-vibe start
```

This starts the FastAPI backend + embedded SQLite worker at `http://127.0.0.1:8000` and launches the Next.js Studio UI at `http://localhost:3000`.

Useful CLI commands:

```bash
uv run music-vibe start --backend-only                  # Start only the FastAPI backend
uv run music-vibe profiles                              # List registered genre profiles (Pop, Jazz, R&B/Neo-Soul)
uv run music-vibe mcp                                   # Run the local stdio MCP server
uv run music-vibe benchmark --markdown-out ../docs/BENCHMARKS.md  # Profile laptop RAM, speed & accuracy
uv run music-vibe evaluate --audio song.wav --chords song.lab --beats song.beats --key "Eb major"  # Score a real annotated recording (mir_eval; needs the eval extra)
uv run music-vibe analyze song.musicxml --audio song.wav --output-dir ./out  # Analyze a MusicXML/MXL/MIDI score (standalone or paired with audio, e.g. from muscriptor.kyutai.org)
```

### 3. Optional Cloud AI & MIR Backend Environment Variables

Only needed if running outside **Antigravity Plugin Mode** or customizing MIR backends:

```bash
export MUSIC_VIBE_AI_MODE=gemini          # "antigravity" | "gemini" | "claude"
export GEMINI_API_KEY="your-gemini-key"
export ANTHROPIC_API_KEY="your-claude-key"

# Optional MIR overrides (auto-falls back to laptop-lightweight CPU runners)
export MUSIC_VIBE_STEM_BACKEND=auto            # "auto" | "demucs" | "lightweight_hpss"
export MUSIC_VIBE_TRANSCRIPTION_BACKEND=auto   # "auto" | "muscriptor" | "lightweight_f0"
export MUSIC_VIBE_MUSCRIPTOR_MODEL_SIZE=small  # "small" (CPU) | "medium" (MPS/GPU) | "large"
export MUSIC_VIBE_VOCAL_CRITIC_URL=""          # Optional remote opendilab/VocalCritic vLLM URL
```

### 4. Verify Tests & Builds

```bash
# Backend tests & linter
cd backend
uv run pytest -v
uv run ruff check src tests

# Frontend lint & production build
cd ../frontend
pnpm run lint
pnpm run build
```

---

## Roadmap

- [x] **Phase 1 — Laptop-First Foundation & Extensible Core**: Monorepo, `music-vibe start` CLI, SQLite WAL + sequential worker, Canonical IR v1.1, `GenreProfileRegistry` (`modern_pop`, `jazz`), DAG `AnalyzerRegistry`, `.mvibe.zip` bundler, Gemini/Claude adapters, Antigravity Plugin/MCP, and Studio Web UI.
- [x] **Phase 2 — Local Python MIR, MuScriptor, Pop/Jazz Theory & Vocal Performance**: Audio prep, pluggable sequential stem separation (Demucs + laptop HPSS), beat/swing tracking, form segmentation, MuScriptor + lightweight CPU F0 & `music21` MusicXML/TAB transcription, Pop/Jazz CQT-Viterbi chord recognizer, Pop/Jazz symbolic theory passes (Roman numerals, cadences, modal interchange, `ii–V–I`, tritone subs, chord-scales), two-tier conditional `VocalPerformancePass` (CPU acoustics + Gemini Multimodal / optional `VocalCritic` vLLM), and inline chord overrides.
- [x] **Phase 3 — Multi-Format Sheet Music Engine (Western Verovio, Jianpu SVG, Guitar TAB)**: Enriched `music21` MusicXML & two-track MIDI exporter, Verovio Western Staff SVG, custom movable-do Jianpu (简谱) SVG, 6-string Guitar TAB + Pop/Jazz chord diagrams SVG, Dual stacked views with `data-measure-id`/`data-note-id` sync geometry, print-ready PDF view, synced audio player bar, and automatic notation cache invalidation on overrides.
- [x] **Phase 4 — Grounded Theory & Vocal Essay Engine + Citations & PDF Export**: Pop/Jazz/Vocal depth-adaptive rubrics shared across Antigravity Plugin/MCP (`get_essay_rubric`), Gemini, and Claude; programmatic `[[m.X]]` citation validator with hallucination detection; inline Western/Jianpu/Guitar TAB SVG score excerpts; interactive `EssayReader` with clickable `[m.X · 0:XX]` jump-to-audio badges; and standalone Markdown & Print-to-PDF HTML exports.
- [x] **Phase 5 — 4K Remotion Video Studio, Dynamic Visualizers & Q&A A/B Comparisons**: 4K UHD (`3840×2160` default, `1080p` fast preset) Remotion composition with scrolling vector sheet music, Recognized Chord Progression Strip, 5 Dynamic Focus Visualizers (melody contour, chord keyboard/fretboard, rhythm/swing wheel, vocal pitch/vibrato HUD, instrument spotlight), readability-budget storyboard generator & validator, local FluidSynth + built-in electric-piano Q&A A/B audio synthesis, live `@remotion/player` Multi-Track Timeline UI, and sequential hardware-accelerated MP4 render & download pipeline.
- [x] **Phase 6 — Laptop Benchmarking, Accuracy Tuning & Extensibility Verification**: Added 3rd starter genre plugin (`rnb_neosoul` — R&B / Neo-Soul) + `NeoSoulVoicingPass` with zero core/UI changes; built `music-vibe benchmark` RAM/runtime/accuracy profiler ([docs/BENCHMARKS.md](docs/BENCHMARKS.md)); tuned downbeat phase alignment, bass-weighted cadential key estimation, conditional instrumental vocal filtering, and storyboard readability (`445.9 MiB` peak RSS, `100%` chord root & key accuracy across Pop, Jazz & R&B/Neo-Soul).