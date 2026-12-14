# Music Vibe — System & Product Design Document

## 1. Overview & Goals

**Music Vibe** is an expandable, web-based automatic music theory analysis platform. Given an input audio file, the system analyzes the music and produces three synchronized deliverables:

1. **Dual-Format Sheet Music**: Western staff notation and Numbered Musical Notation (**Jianpu / 简谱**), with adaptive layouts depending on music genre and user preference.
2. **Music Theory Analysis Essay**: A structured, deeply grounded essay covering form, harmony, melody, rhythm, and genre-specific techniques—with clickable measure/timestamp references and embedded score excerpts.
3. **Play-Through Analysis Video (with Pre-Render Draft & Timeline)**: A synchronized play-through video displaying scrolling sheet music, live chords/Roman numerals, and concise on-screen theory explanations—**preceded by an interactive Draft & Timeline review/edit step** before final video rendering.

### Core Design Principles
- **Expandable by Design**: Launch with **Modern Pop** and **Jazz** profiles, built on a plugin/registry architecture so new genres (Classical, R&B/Neo-Soul, Rock, C-Pop/Folk, Orchestral) and deeper analysis modules can be added without modifying the core pipeline.
- **Single Canonical Timeline (IR)**: Every output reads from one unified, beat-and-timestamp-aligned Intermediate Representation (`analysis.json` + MusicXML) so sheet music, essay citations, and video frames never drift out of sync.
- **Symbolic Grounding (Zero Audio Hallucination)**: Deterministic MIR + symbolic theory analyzers compute verified musical facts first; Cloud LLMs synthesize readable essays and video callout scripts strictly grounded in that verified data.
- **Human-in-the-Loop Controls**: Users can inspect/correct detected keys, chords, or sections—and edit the **Video Draft & Timeline** with real-time preview—before committing to a full MP4 render.
- **Stage-Level Caching**: Expensive ML stages (stem separation, transcription, chord recognition) are cached per project so users can iterate instantaneously on notation views, essays, or video drafts.

---

## 2. System Architecture

```mermaid
flowchart TD
    UI["Web UI (Next.js + React + Remotion Player)"]
    API["Backend API & Orchestrator (FastAPI + SSE)"]
    DB["Metadata Store (PostgreSQL / SQLite)"]
    STORE["Artifact Storage (Local / S3)"]
    QUEUE["Task Queue (Celery / Redis)"]

    subgraph WORKERS["Processing Workers"]
        MIR["Local Python MIR Worker (Demucs, Beats, AMT, Chords, Form)"]
        THEORY["Symbolic & Theory Engine (Python: music21 + Genre/Analyzer Plugins)"]
        NOTATION["Notation Engine (MusicXML -> Verovio SVG + Jianpu SVG)"]
        VIDEO["Video Render Worker (Remotion + FFmpeg -> MP4)"]
    end

    CLOUD["Cloud LLM APIs (Gemini & Claude — Essay & Video Draft)"]

    UI <-->|"REST + SSE Progress"| API
    API <--> DB
    API <--> STORE
    API --> QUEUE
    QUEUE --> MIR
    QUEUE --> THEORY
    QUEUE --> NOTATION
    QUEUE --> VIDEO

    MIR --> STORE
    THEORY --> STORE
    NOTATION --> STORE
    VIDEO --> STORE

    THEORY <--> CLOUD
    API <--> CLOUD
```

### Architectural Highlight: Preview-to-Render Parity
By using **Remotion** (React-based programmatic video), the exact same React composition that powers the **interactive Video Draft preview** in the Web UI (`@remotion/player`) is rendered frame-by-frame by the **Video Render Worker** into the final 1080p MP4. What the user reviews and edits on the timeline is guaranteed to match the exported video pixel-for-pixel.

---

## 3. Expandable Plugin Architecture (Pop, Jazz & Future Genres)

To make deeper analysis and new genres cleanly extensible, the pipeline is driven by two registries:

1. **`GenreProfileRegistry`**: Declares how a genre configures stems, transcription, chord vocabulary, theory passes, notation defaults, essay rubric, and video callout priorities.
2. **`AnalyzerRegistry`**: Independent, composable analysis passes that read and enrich the Canonical IR (`analysis.json`).

```mermaid
flowchart LR
    AUDIO["Normalized Audio"] --> DETECT["Genre Classifier / User Selection"]
    DETECT --> PROFILE["Active GenreProfile"]

    PROFILE --> STEMS["Stem Routing Strategy"]
    PROFILE --> TRANS["Transcription & Quantizer Strategy"]
    PROFILE --> CHORDS["Chord Vocabulary & Recognizer"]
    PROFILE --> PASSES["Ordered Analyzer Passes (DAG)"]
    PROFILE --> NOTATE["Notation Layout Profile"]
    PROFILE --> PROMPT["Essay Rubric & Callout Rules"]
```

### Initial Genre Profiles vs. Future Expansion

| Dimension | Modern Pop Profile (v1) | Jazz Profile (v1) | Future Profiles (e.g., Classical / Rock / Folk) |
| :--- | :--- | :--- | :--- |
| **Stem Routing** | Vocals (lead), Bass, Keys/Guitar (harmony), Drums (groove) | Lead Horn/Vocal/Piano RH (lead), Piano/Guitar Comping, Upright/Electric Bass, Ride/Drums | Pluggable (e.g., Solo Piano split LH/RH; Guitar tabs; SATB/Orchestral) |
| **Rhythm & Quantization** | Straight 16th/8th grid; syncopation & backbeat detection | Swing ratio estimation (`straight` vs. `swing 8ths`), triplet/rubato-aware quantization | Tempo rubato curves, compound meters, odd time signatures |
| **Chord Vocabulary** | Triads, `sus2/sus4`, `add9`, 7ths, power/slash chords, bass inversions | Extended & altered chords (`maj7`, `m7`, `9/11/13`, `#11`, `b9/#9`, `alt`, `m7b5`, `dim7`, slash/polychords) | Classical figured bass / Neapolitan / Augmented 6th; Rock power chords |
| **Theory Analyzer Passes** | `KeyModePass`, `FunctionalHarmonyPass`, `PopHookFormPass`, `ModalInterchangePass`, `MelodicContourPass`, `GrooveDensityPass` | `KeyCenterModulationPass`, `JazzHarmonyPass` (ii-V-I, turnarounds, tritone subs, backdoor), `ChordScalePass` (Dorian, Mixolydian, Lydian, Altered), `GuideTonePass`, `JazzFormPass` (AABA, 12-Bar Blues, Head/Solo), `SwingSyncopationPass` | `CounterpointVoiceLeadingPass`, `SonataFormPass`, `PentatonicOrnamentPass` |
| **Default Notation** | Lead sheet (Melody + Chord Symbols) in Western & Jianpu; optional lyrics | Real Book-style Lead Sheet (Melody/Solo + Rich Jazz Chords + Swing feel + Rehearsal letters) in Western & optional Jianpu | Grand staff (Piano), Tablature (Guitar), Multi-staff score |
| **Essay & Video Focus** | Form energy arc, chorus hook construction, chord loops, borrowed chords, production/groove shifts | Harmonic movement (ii-V-I chains, substitutions), tonicizations/modulations, tension/color tones, chord-scale choices, phrasing over changes | Theme & development, counterpoint, orchestration |

### Adding a New Analyzer or Genre Later
Each analyzer implements a lightweight Python interface:

```python
class TheoryAnalyzer(Protocol):
    id: str
    depends_on: list[str]  # DAG ordering (e.g., ["key_detection", "chord_recognition"])

    def run(self, ir: MusicalIR, profile: GenreProfile) -> AnalyzerOutput:
        """Enrich ir.theory_findings and/or annotate measures/chords/notes."""
```

Adding deeper jazz analysis (e.g., **Voice-Leading / Guide-Tone Tracking** or **Improvisation Target-Note Analysis**) or a new genre requires only registering a new analyzer class or YAML/Python `GenreProfile`—no changes to the UI, notation renderer, or video engine.

---

## 4. Canonical Musical Intermediate Representation (IR)

All stages read and write a versioned JSON schema (`analysis.json`) paired with a clean `score.musicxml`.

```json
{
  "schema_version": "1.0",
  "metadata": {
    "title": "Example Track",
    "duration_sec": 214.5,
    "genre_profile": "jazz",
    "bpm_global": 132.0,
    "time_signature": "4/4",
    "feel": { "type": "swing", "swing_ratio": 0.63 },
    "global_key": { "tonic": "Bb", "mode": "major" }
  },
  "timeline": {
    "beats": [
      { "index": 0, "time_sec": 0.42, "measure": 1, "beat_in_measure": 1, "is_downbeat": true }
    ],
    "measures": [
      { "number": 1, "start_sec": 0.42, "end_sec": 2.24, "time_signature": "4/4", "key": "Bb major" }
    ]
  },
  "sections": [
    { "id": "sec_1", "label": "Head (A1)", "start_measure": 1, "end_measure": 8, "start_sec": 0.42, "end_sec": 14.9 }
  ],
  "tracks": [
    {
      "id": "lead",
      "role": "melody",
      "instrument": "tenor_sax_or_vocal",
      "notes": [
        {
          "id": "n_001",
          "midi": 69,
          "pitch_name": "A4",
          "jianpu": { "degree": "7", "accidental": "", "octave_shift": 0 },
          "measure": 1,
          "beat": 1.5,
          "duration_beats": 1.0,
          "start_sec": 0.65,
          "end_sec": 1.10,
          "chord_relation": "maj7 (guide tone)"
        }
      ]
    }
  ],
  "harmony": [
    {
      "id": "ch_001",
      "measure": 1,
      "beat": 1.0,
      "start_sec": 0.42,
      "end_sec": 2.24,
      "symbol": "Cm9",
      "root": "C",
      "quality": "min9",
      "bass": "C",
      "roman_numeral": "ii9",
      "key_context": "Bb major",
      "function": "predominant",
      "jazz_tags": ["ii-V-I_start"],
      "recommended_scale": "C Dorian"
    }
  ],
  "theory_findings": [
    {
      "id": "find_01",
      "category": "harmony",
      "type": "tritone_substitution",
      "importance": 0.92,
      "measure_range": [15, 16],
      "time_range": [26.4, 30.1],
      "summary": "B7(#11) substitutes for F7 (V7) resolving chromatically down to Bbmaj7.",
      "evidence": { "chords": ["Cm7", "B7#11", "Bbmaj7"], "roman": ["ii7", "bII7", "Imaj7"] }
    }
  ]
}
```

### Non-Destructive User Overrides (`overrides.json`)
If MIR misidentifies a key, chord, or section label, the user edits it in the Web UI. Edits are stored in a separate `overrides.json` patch file. Re-running the **Theory → Notation → Essay → Video Draft** stages applies `overrides.json` on top of the cached MIR output in seconds without re-running audio ML models.

---

## 5. Multi-Format Sheet Music Engine

The notation engine consumes the Canonical IR and outputs both **Western Musical Notation** and **Numbered Musical Notation (Jianpu)** with **SVG element IDs and bounding-box geometry** for synchronized highlighting in both the Web UI and the play-through video.

### 5.1 Western Staff Notation
- **Pipeline**: `Canonical IR` → quantization & enharmonic spelling pass (key-aware sharp/flat selection, e.g., `Gb` in Bb minor vs. `F#` in D major) → `MusicXML` (`music21`) → **Verovio** (SVG engraving + per-measure/per-note bounding boxes) + PDF export.
- **Pop & Jazz Engraving Features**:
  - Chord symbols rendered cleanly above the staff (including jazz extensions like `Δ7`, `ø7`, `7alt`).
  - Rehearsal marks (`[Intro]`, `[Chorus]`, `[A]`, `[B]`, `[Solo]`), tempo/swing markings, and optional Roman numeral annotations below the staff.

### 5.2 Numbered Musical Notation (Jianpu / 简谱)
- **Pipeline**: `Canonical IR` → `Jianpu IR` → **Custom Deterministic SVG Renderer** (shared between backend PDF export and frontend/Remotion interactive display).
- **Why Custom SVG over LilyPond-Only?**
  - Produces crisp vector typography with deterministic `data-measure-id` and `data-note-id` attributes, enabling exact cursor tracking and note-level highlighting in both the Web UI and Remotion video.
  - Supports clean PDF export via Playwright/Chromium print-to-PDF or SVG-to-PDF.
- **Jianpu Features**:
  - Movable-Do header (`1=Bb 4/4`, updating automatically on modulations: `1=Bb → 1=B`).
  - Scale degrees `1–7`, `#`/`b` accidentals, octave dots above/below, rhythm underlines (8th/16th/32nd), prolongation dashes (`-`), augmentation dots, ties/slurs, rests (`0`), barlines, and aligned chord symbols above each beat.

### 5.3 Adaptive Notation Rules (Configurable per Genre & User)
- Users can toggle **Western Only**, **Jianpu Only**, or **Dual View** (Western + Jianpu stacked measure-for-measure) at any time in the Web UI and in the Video Draft settings.
- Genre defaults (e.g., Lead Sheet for Pop/Jazz) are extensible to Grand Staff, Multi-Staff, or Tablature in future profiles.

---

## 6. Grounded Music Theory Essay Engine

### Generation Pipeline
1. **Fact-Pack Assembly**: Extract a structured, token-efficient summary of `analysis.json` (sections, chord progressions by section, detected modulations, cadences, jazz patterns, melodic statistics, swing/groove profile).
2. **Genre-Specific Prompting (Cloud LLM)**: Apply the active `GenreProfile.essay_rubric` plus user-selected depth (`Accessible`, `Intermediate`, `Deep Theory / Conservatory`).
3. **Citation & Fact Verification**: Every claim referencing a bar or chord (e.g., `[[m.15-16]]`) is validated against `analysis.json` and enriched with clickable timestamps and **inline SVG score excerpts** rendered automatically for highlighted passages.

### Essay Structure
1. **At-a-Glance Musical Profile**: Key center(s), BPM, time signature, groove/swing feel, vocal/melodic range, overall form diagram.
2. **Form & Structural Arc**: Section-by-section walkthrough explaining pacing, contrast, and climaxes (e.g., Pop Pre-Chorus lift; Jazz Head → Solo Chorus structure).
3. **Harmonic Analysis**: Functional progressions, cadences, secondary dominants, modal interchange (Pop) / ii–V–I chains, tritone substitutions, chord-scale relationships, and guide-tone movement (Jazz).
4. **Melodic & Rhythmic Analysis**: Recurring motifs, chord-tone vs. color-tone usage (9ths, 11ths, 13ths), syncopation, phrasing, and groove interplay.
5. **Guided Listening Highlights**: Chronological list of standout musical moments with embedded mini-scores and jump-to-audio buttons.

---

## 7. Play-Through Analysis Video & Pre-Render Draft Workflow

Per your requirement, video generation is explicitly split into **two distinct phases**: **(1) Draft & Timeline Generation + Interactive Review**, followed by **(2) Final MP4 Rendering**.

```mermaid
sequenceDiagram
    participant U as User (Web UI)
    participant API as Backend API
    participant LLM as Cloud LLM
    participant PLAY as Remotion Player (Browser)
    participant REND as Video Render Worker

    API->>LLM: analysis.json + genre callout rules
    LLM-->>API: Draft storyboard.json (timed callouts, layout cues, highlights)
    API-->>U: Video Draft & Timeline ready for review
    U->>PLAY: Preview play-through video live in browser
    U->>U: Edit callout text, timing, notation mode, theme on Timeline Editor
    U->>API: Save updated storyboard.json & click "Approve & Render MP4"
    API->>REND: Render job (audio + SVG scores + approved storyboard.json)
    REND-->>API: Final 1080p MP4 + progress events (SSE)
    API-->>U: Video ready to watch & download
```

### 7.1 Play-Through Video Layout (1920×1080, 16:9)

```text
┌────────────────────────────────────────────────────────────────────────────┐
│  TRACK TITLE (Artist)   │ Key: Bb Maj │ 132 BPM (Swing) │ [A1][A2][B][A3]  │  <- Top HUD & Section Progress
├────────────────────────────────────────────────────────────────────────────┤
│                                                                            │
│   ┌────────────────────────────────────────────────────────────────────┐   │
│   │  SCROLLING / SYSTEM-ADVANCING SHEET MUSIC (Western / Jianpu / Dual)│   │  <- Main Score Stage
│   │  • Smooth beat-synced playhead                                     │   │     (active measure & notes
│   │  • Highlighted active notes + chord symbols above staff            │   │      highlighted in real time)
│   └────────────────────────────────────────────────────────────────────┘   │
│                                                                            │
│                                            ┌────────────────────────────┐  │
│                                            │ 💡 TRITONE SUBSTITUTION    │  │  <- Timed Theory Callout
│                                            │ m.15–16: B7(#11) replaces  │  │     (auto-paced, non-overlapping)
│                                            │ F7 for chromatic bass line │  │
│                                            └────────────────────────────┘  │
├────────────────────────────────────────────────────────────────────────────┤
│  PREV: Cm9   │  ▶ CURRENT: B7(#11)  (bII7 · Lydian Dominant)  │ NEXT: BbΔ7 │  <- Live Harmony & Scale Bar
│  [ Mini Piano Roll / Chord-Tone Highlight + Audio Waveform Progress ]      │
└────────────────────────────────────────────────────────────────────────────┘
```

### 7.2 Video Draft & Timeline Schema (`storyboard.json`)

Before rendering, the system generates a human-editable `storyboard.json`:

```json
{
  "version": "1.0",
  "video_config": {
    "resolution": "1920x1080",
    "fps": 30,
    "theme": "midnight_studio",
    "notation_mode": "dual",
    "show_roman_numerals": true,
    "show_chord_scales": true,
    "show_piano_roll_hud": true
  },
  "tracks": {
    "view_segments": [
      { "id": "v1", "start_measure": 1, "end_measure": 16, "notation_mode": "dual", "focus": "score" },
      { "id": "v2", "start_measure": 17, "end_measure": 24, "notation_mode": "western", "focus": "harmony_zoom" }
    ],
    "callouts": [
      {
        "id": "c1",
        "start_sec": 0.5,
        "end_sec": 6.0,
        "anchor_measure": 1,
        "category": "overview",
        "title": "Opening Groove & Key",
        "body": "Bb Major · Swing 8ths at 132 BPM. Opens with a classic ii9–V13 turnaround.",
        "highlight_measures": [1, 2],
        "position": "top-right"
      },
      {
        "id": "c2",
        "start_sec": 26.4,
        "end_sec": 32.0,
        "anchor_measure": 15,
        "category": "harmony",
        "title": "Tritone Substitution",
        "body": "B7(#11) replaces F7, creating a smooth chromatic bass line C → B → Bb.",
        "highlight_measures": [15, 16],
        "position": "top-right"
      }
    ]
  }
}
```

### 7.3 Smart Callout Pacing Rules (Draft Generator)
- **Readability Budget**: Each callout displays for `max(3.5s, word_count / 3.2s)` and stays strictly ≤ 22 words so viewers can read while listening.
- **No Visual Clutter**: Callouts never overlap each other and leave breathing room (at least 1.5s gap) between consecutive annotations.
- **Musical Anchoring**: Callouts snap to measure/section boundaries (`anchor_measure`) and highlight the exact target bars on the score.

---

## 8. Web UI Design & User Experience

The Web UI is designed as a focused **Music Analysis Studio** with four main views:

1. **Home / Upload Workspace**
   - Drag-and-drop audio upload (`.mp3`, `.wav`, `.flac`, `.m4a`) with duration & waveform preview.
   - Genre selector (`Auto-detect`, `Modern Pop`, `Jazz`) + initial preferences (default notation view, essay depth).
   - Recent projects grid with status badges (`Analyzing`, `Draft Ready`, `Video Rendered`).

2. **Live Pipeline Progress Screen**
   - Visual stepper showing cached vs. running stages:
     `Audio Prep` → `Stem Separation` → `Beats & Transcription` → `Chords & Form` → `Theory Analysis` → `Sheet Music & Essay` → `Video Draft`.
   - Real-time updates via Server-Sent Events (SSE).

3. **Analysis Studio (Persistent Audio Player + 3 Main Tabs)**
   - **Tab 1 — Sheet Music**:
     - Switch instantaneously between **Western**, **Jianpu**, and **Dual** view.
     - Click any measure or note to seek playback; active measure highlights as audio plays.
     - Inline **"Quick Fix"** mode to correct a key, chord symbol, or section boundary (writes to `overrides.json` and refreshes downstream views).
     - Export buttons: `PDF (Western)`, `PDF (Jianpu)`, `PDF (Dual)`, `MusicXML`, `MIDI`.
   - **Tab 2 — Theory Essay**:
     - Clean reading layout with table of contents, embedded SVG score snippets, and clickable `[m.15 · 0:26]` badges that jump the bottom audio player directly to that moment.
     - Controls to switch depth (`Accessible` / `Intermediate` / `Advanced`) or regenerate with custom focus (e.g., *"Focus more on vocal phrasing and modal borrowing"*).
     - Export buttons: `Markdown`, `PDF`.
   - **Tab 3 — Video Draft & Timeline Studio**:
     - **Top Half**: Live **Remotion Player** rendering the actual play-through composition with play/pause/scrub synced to the audio.
     - **Bottom Half**: **Interactive Multi-Track Timeline**:
       - *Audio Waveform & Beat/Measure Ruler*
       - *Sections Track* (Intro / Verse / Chorus / Head / Solo)
       - *Chords Track* (showing chord changes & Roman numerals)
       - *Callouts Track* (draggable/resizable explanation blocks—click any block to edit title, body, highlighted measures, or add/delete callouts)
       - *Display Settings Sidebar* (theme, Western/Jianpu/Dual toggle, HUD toggles)
     - **Primary CTA**: **"Approve Draft & Render MP4"** (with estimated render time, live progress bar, and final video player + MP4 download).

---

## 9. Concrete Tech Stack & API Surface

### Recommended Stack

| Layer | Technology | Rationale |
| :--- | :--- | :--- |
| **Frontend Web UI** | **Next.js (App Router) + TypeScript + Tailwind CSS + Zustand** | Fast, rich interactive studio; seamless integration with Remotion Player & SVG score components |
| **Backend API** | **FastAPI (Python 3.12)** + **SSE** | Native interop with Python MIR/music21 ecosystem; clean typed schemas (Pydantic) |
| **Job Queue & DB** | **Celery + Redis** (or Dramatiq) + **SQLite (dev) / PostgreSQL (prod)** | Reliable async execution for long-running MIR & video render jobs |
| **MIR & Audio ML (v1: Local Python)** | `ffmpeg`, `demucs` (or `audio-separator` / BS-RoFormer), `allin1` (beats + structure), **Basic Pitch** / **RMVPE** (transcription), **BTC / Chordino** (large-vocab Jazz+Pop chords) | Runs locally in Python workers for v1 behind an abstract `MIRRunner` interface, keeping future Cloud GPU offload (e.g., Modal/Replicate) drop-in ready |
| **Symbolic & Theory** | `music21`, `pretty_midi`, custom Pop/Jazz analyzer plugins | Rich symbolic representation, MusicXML generation, harmonic/melodic computation |
| **Sheet Music Rendering** | **Verovio** (WASM/Node/Python for Western SVG) + **Custom SVG Jianpu Renderer** | Frame-accurate measure/note geometry for both Web UI and video highlighting |
| **Cloud LLM APIs** | **Gemini** (`google-genai`) & **Claude** (`anthropic`) via pluggable `LLMProvider` interface | Primary providers for grounded music theory essays & concise video storyboard drafting; configurable per task or user preference |
| **Video Engine** | **Remotion** (`@remotion/player` + `@remotion/renderer` + `ffmpeg`) | Single codebase for interactive browser preview and 1080p MP4 export |

### Core API Endpoints

```text
POST   /api/projects                          # Upload audio + create project
GET    /api/projects                          # List projects
GET    /api/projects/{id}                     # Project status & metadata
POST   /api/projects/{id}/analyze             # Trigger pipeline (supports stage resume)
GET    /api/projects/{id}/events              # SSE stream of pipeline & render progress

GET    /api/projects/{id}/analysis            # Fetch Canonical IR (analysis.json + overrides)
PATCH  /api/projects/{id}/overrides           # Save user corrections (key/chords/sections) & re-derive

GET    /api/projects/{id}/sheet-music         # Fetch Western SVG, Jianpu SVG, MusicXML, or PDF export
GET    /api/projects/{id}/essay               # Fetch theory essay (Markdown + structured sections)
POST   /api/projects/{id}/essay/regenerate    # Regenerate essay with new depth/focus prompt (Gemini or Claude)

GET    /api/projects/{id}/video/draft         # Fetch storyboard.json for Timeline Editor
PUT    /api/projects/{id}/video/draft         # Save user edits to storyboard.json
POST   /api/projects/{id}/video/draft/auto    # Re-generate draft storyboard from current analysis
POST   /api/projects/{id}/video/render        # Approve draft & enqueue final MP4 render
GET    /api/projects/{id}/video/download      # Stream / download rendered MP4
```

---

## 10. Key Technical Risks & Mitigations

| Risk | Why It Matters | Mitigation |
| :--- | :--- | :--- |
| **Jazz Chord Recognition Accuracy** | Standard MIR chord recognizers only predict 24 major/minor triads, missing `m9`, `7alt`, `m7b5`, and slash chords. | Use a large-vocabulary chord model (e.g., BTC / 170-class chord vocabulary) combined with stem-aware harmonic validation (bass + comping stems) and expose quick inline chord editing in the Web UI. |
| **Messy Raw Audio-to-MIDI Sheet Music** | Raw AMT outputs dense, unquantized notes that produce unreadable scores. | Separate lead/vocal melody first, apply genre-aware quantization (straight vs. swing), filter micro-notes/overtones, and default Pop/Jazz to a clean **Lead Sheet** (melody + chords) rather than cluttered full-band reduction. |
| **LLM Music Theory Hallucinations** | LLMs invent chords, keys, or bar numbers if left unconstrained. | Pass verified `analysis.json` as strict ground truth to Gemini/Claude, use structured JSON output schemas for citations, and validate every `[[m.X]]` reference programmatically before displaying. |
| **Long Render Times / Wasted Renders** | Rendering a 4-minute 1080p video takes significant CPU/GPU time if users have to re-render repeatedly to fix typos or layout. | **Draft & Timeline Review Gate**: Users preview the exact Remotion composition live in-browser and approve `storyboard.json` before triggering a single final MP4 render. |
| **Local Python MIR Compute Speed** | Stem separation + transcription on CPU can take minutes per song. | Run locally in Python for v1 with aggressive stage-level caching (`stems/`, `mir/`) and automatic GPU/MPS acceleration when available, behind a `MIRRunner` interface ready for future Cloud GPU offloading. |

---

## 11. Proposed Repository Structure

```text
music_vibe/
├── backend/
│   ├── pyproject.toml
│   └── src/music_vibe/
│       ├── api/                  # FastAPI routes, schemas, SSE events
│       ├── core/                 # Pipeline orchestrator, caching, storage, overrides
│       ├── profiles/             # GenreProfile registry (pop.py, jazz.py, base.py)
│       ├── mir/                  # Local Python MIR runners (stems, beats, AMT, chords, form)
│       ├── theory/               # Canonical IR, quantizer, AnalyzerRegistry & passes
│       ├── notation/             # MusicXML builder, Verovio wrapper, Jianpu SVG engine
│       ├── llm/                  # Pluggable LLMProvider adapters (gemini.py, claude.py)
│       ├── essay/                # Grounded LLM essay generator, citation validator, PDF
│       ├── storyboard/           # Video draft & timeline auto-generator + pacing rules
│       └── workers/              # Async task definitions
├── frontend/                     # Next.js Web UI
│   ├── src/app/                  # Pages: Dashboard, Project Studio
│   ├── src/components/
│   │   ├── sheet-music/          # Interactive Western / Jianpu / Dual viewer + overrides
│   │   ├── essay/                # Interactive essay reader + inline score snippets
│   │   ├── timeline/             # Multi-track Video Draft & Timeline Editor
│   │   └── player/               # Persistent synced audio controller
│   └── src/remotion/             # Shared Remotion video compositions (Preview + Render)
├── docs/
│   └── DESIGN.md                 # This design document
└── docker-compose.yml
```

---

## 12. Phased Implementation Plan

1. **Phase 1 — Foundation & Extensible Core**: Set up monorepo (`backend/` + `frontend/`), Canonical IR schema, `GenreProfileRegistry` + `AnalyzerRegistry`, `MIRRunner` & `LLMProvider` (Gemini/Claude) interfaces, stage-caching pipeline runner, and upload/job infrastructure.
2. **Phase 2 — Local Python MIR & Pop/Jazz Theory Engine**: Integrate local Python audio prep, stem separation, beat/downbeat tracking, melody transcription, Pop+Jazz chord recognition, and core theory analyzers (keys, Roman numerals, Pop form/modal borrowing, Jazz ii–V–I / tritone subs / chord-scales) + overrides API.
3. **Phase 3 — Dual Sheet Music Engine & UI**: Build MusicXML → Verovio Western SVG renderer and custom Jianpu SVG renderer with measure/note IDs; ship the interactive **Sheet Music Tab** with synced playback and inline corrections.
4. **Phase 4 — Grounded Theory Essay Engine & UI**: Wire up **Gemini & Claude** adapters, Pop & Jazz essay rubrics, citation validator, embedded SVG score excerpts, and Markdown/PDF export in the **Essay Tab**.
5. **Phase 5 — Video Draft, Timeline Editor & Remotion Renderer**: Build the storyboard auto-generator (Gemini/Claude + deterministic pacing), Remotion play-through composition (scrolling score + live harmony HUD + timed callouts), multi-track **Timeline Editor** with live in-browser preview, and the headless MP4 render worker.
6. **Phase 6 — Hardening & Extensibility Verification**: Tune Pop & Jazz accuracy on benchmark tracks, polish UX, and add a third starter profile (e.g., `solo_piano` or `rnb`) to validate end-to-end plugin extensibility.
