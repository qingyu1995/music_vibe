# Music Vibe — System & Product Design Document

## 1. Overview & Goals

**Music Vibe** is an expandable, **laptop-lightweight**, web-based automatic music theory analysis platform. Given an input audio file, the system analyzes the music—including **vocal performance** whenever vocals are present—and produces three synchronized deliverables:

1. **Multi-Format Sheet Music**: Western staff notation, Numbered Musical Notation (**Jianpu / 简谱**), and **Guitar Tablature (TAB)**, with adaptive layouts depending on music genre and user preference.
2. **Music Theory & Vocal Analysis Essay**: A structured, deeply grounded essay covering form, harmony, melody, rhythm, genre-specific techniques, and (for vocal tracks) vocal performance—with clickable measure/timestamp references and embedded score excerpts.
3. **4K Play-Through Analysis Video (with Interactive Draft, Timeline & Q&A Comparisons)**: A synchronized **4K UHD (`3840×2160`)** play-through video displaying scrolling sheet music, live recognized chord progressions, dynamic focus-adaptive visualizers (melody, chords, rhythm, vocals, instruments), and concise theory explanations—**preceded by a human-readable interactive Draft & Timeline studio** where users can refine cues and even ask "what-if" questions (e.g., comparing two chord choices with synthesized audio A/B playback inside the video) before rendering.

### Core Design Principles
- **Laptop-First Lightweight Deployment**: Designed from day one to run comfortably on a single laptop computer (e.g., 16 GB RAM MacBook/Windows/Linux laptop, with or without a discrete GPU) paired with a Cloud AI or Antigravity backend. No mandatory Docker cluster, Postgres server, or Redis/Celery stack—just a single local command (`music-vibe start`) backed by SQLite, local filesystem storage, and sequential low-memory local audio model execution.
- **Expandable by Design**: Launches with **Modern Pop** (including vocal performance analysis) and **Jazz** profiles via a plugin/registry architecture so new genres (Classical, R&B/Neo-Soul, Rock, C-Pop/Folk, Orchestral) and deeper analysis passes can be added without modifying the core pipeline.
- **Single Canonical Timeline (IR)**: Every output reads from one unified, beat-and-timestamp-aligned Intermediate Representation (`analysis.json` + `score.musicxml`) so sheet music, essay citations, and 4K video frames stay strictly synchronized.
- **Symbolic Grounding (Zero Hallucinated Chords/Bars)**: Deterministic Music Information Retrieval (MIR) + symbolic theory analyzers compute verified musical facts first; AI models (via Antigravity Plugin or Cloud LLM APIs) synthesize readable essays, video storyboards, and Q&A comparisons grounded strictly in that verified data.
- **Human-in-the-Loop & Portable Workspaces**: Users can inspect/correct detected keys, chords, or sections, review/edit the **Video Draft** in a visual UI before rendering, and **download/re-upload portable stage caches (`.mvibe.zip`)** to pause, resume, or re-run analysis later without repeating expensive audio processing.

### Glossary

| Term | Meaning |
| :--- | :--- |
| **MIR** | **Music Information Retrieval** — signal-processing and machine-learning algorithms that extract structured musical data (tempo, beats, stems, notes, chords, key, vocal pitch, sections) from raw audio. |
| **AMT** | **Automatic Music Transcription** — converting audio waveforms into symbolic notes (MIDI / MusicXML). |
| **IR** | **Intermediate Representation** — the canonical structured timeline (`analysis.json` + `score.musicxml`) shared by all downstream modules. |
| **Jianpu (简谱)** | Numbered musical notation using movable-do scale degrees (`1–7`), octave dots, and rhythm underlines/dashes. |
| **TAB** | Guitar/bass tablature indicating exact string and fret positions alongside rhythm and chord diagrams. |

---

## 2. System Architecture (Laptop-First & Dual AI Mode)

To stay lightweight on a laptop, the entire local runtime ships as a single lightweight app (**FastAPI + built-in SQLite task worker + Next.js/Remotion frontend**) with **sequential stage execution** (models are loaded one stage at a time and unloaded immediately afterward to keep peak RAM ≤ 4–6 GB).

```mermaid
flowchart TD
    UI["Web UI (Next.js + React + Remotion Player)"]
    API["Local Backend (FastAPI + SSE + Embedded SQLite Worker)"]
    DB["Local Metadata & Job Queue (SQLite WAL)"]
    STORE["Local Project Workspace + Portable .mvibe.zip Bundles"]

    subgraph LOCAL["Local Lightweight Pipeline (Sequential Load/Unload)"]
        MIR["Local Python MIR (Demucs, MuScriptor, Beats/Chords, Vocal Acoustic Features)"]
        THEORY["Symbolic & Theory Engine (music21 + Genre/Analyzer Plugins)"]
        NOTATION["Notation Engine (MuScriptor MusicXML/TAB -> Verovio/AlphaTab + Jianpu SVG)"]
        SYNTH["Local Q&A Audio Synth (FluidSynth + MuseScore SoundFont)"]
        VIDEO["4K Video Renderer (Remotion + Hardware-Accelerated FFmpeg)"]
    end

    subgraph AI["Pluggable AI Backend (Zero Heavy Local LLM)"]
        AGY["Option A: Antigravity Plugin + Local MCP Server (No Separate LLM API Key)"]
        CLOUD["Option B: Cloud AI APIs (Gemini & Claude; Optional Remote VocalCritic vLLM)"]
    end

    UI <-->|"REST + SSE Progress"| API
    API <--> DB
    API <--> STORE
    API --> MIR
    MIR --> THEORY
    THEORY --> NOTATION
    THEORY --> SYNTH
    NOTATION --> VIDEO
    SYNTH --> VIDEO

    MIR --> STORE
    THEORY --> STORE
    NOTATION --> STORE
    VIDEO --> STORE

    API <--> AGY
    API <--> CLOUD
```

### Dual AI Execution Modes (Antigravity Plugin + Cloud APIs)

1. **Option A — Antigravity Plugin & Local MCP Server (No Separate Cloud LLM API Key Required)**:
   - Music Vibe ships a native Antigravity plugin at `.agents/plugins/music-vibe/` (`plugin.json`, `mcp_config.json`, `skills/music-theory-analysis/SKILL.md`, `rules/AGENTS.md`) backed by a lightweight local **MCP server** (`music-vibe-mcp`).
   - Instead of calling external LLM REST APIs directly from the backend, your Antigravity agent (powered by your existing Antigravity plan—Gemini or Claude) invokes Music Vibe's local deterministic tools (`run_mir_pipeline`, `get_analysis_ir`, `save_essay`, `save_storyboard`, `generate_qa_comparison`, `render_video`), authors the theory essay, video storyboard draft, and Q&A answers directly, and writes them straight into the project workspace where the Web UI displays them live.
2. **Option B — Standalone Cloud LLM APIs (Gemini & Claude)**:
   - When running the Web UI standalone (outside Antigravity), the backend uses a pluggable `LLMProvider` interface supporting **Gemini** (`google-genai`, including native multimodal audio for vocal critique) and **Claude** (`anthropic`), plus optional programmatic orchestration via the **Antigravity Python SDK** (`google-antigravity`).

### Architectural Highlight: Preview-to-Render Parity
Using **Remotion**, the exact same React/SVG composition that powers the **interactive Video Draft preview** in the Web UI (`@remotion/player`, rendered at smooth `1080p`/`720p` preview scale on a laptop) is rendered frame-by-frame into the final **4K UHD (`3840×2160`) MP4** using hardware-accelerated FFmpeg (`VideoToolbox` on macOS, `NVENC` on NVIDIA, `VAAPI` on Linux, or `libx264` fallback).

---

## 3. Expandable Plugin Architecture (Pop, Jazz & Future Genres)

The pipeline is driven by two registries so deeper analysis modules and new genres plug in cleanly:

1. **`GenreProfileRegistry`**: Configures stem routing, transcription backend, chord vocabulary, analyzer passes, notation defaults, vocal analysis rules, essay rubric, and video focus priorities.
2. **`AnalyzerRegistry`**: Independent, composable analysis passes executed in DAG order to enrich `analysis.json`.

```mermaid
flowchart LR
    AUDIO["Normalized Audio"] --> DETECT["Genre Classifier / User Selection"]
    DETECT --> PROFILE["Active GenreProfile"]

    PROFILE --> STEMS["Stem Routing & Vocal Detection"]
    PROFILE --> TRANS["Transcription & Quantizer (MuScriptor / Fallbacks)"]
    PROFILE --> CHORDS["Chord & Progression Recognizer"]
    PROFILE --> PASSES["Ordered Analyzer Passes (Theory + Conditional Vocal)"]
    PROFILE --> NOTATE["Notation Profile (Western / Jianpu / Guitar TAB)"]
    PROFILE --> PROMPT["Essay Rubric & Visual Focus Priorities"]
```

### Initial Genre Profiles vs. Future Expansion

| Dimension | Modern Pop Profile (v1) | Jazz Profile (v1) | Future Profiles (e.g., Classical / Rock / Folk) |
| :--- | :--- | :--- | :--- |
| **Stem Routing** | Vocals (lead + vocal critique), Bass, Guitar/Keys (harmony), Drums (groove) | Lead Horn/Vocal/Piano RH (lead), Piano/Guitar Comping, Upright/Electric Bass, Drums | Pluggable (e.g., Solo Piano LH/RH; Orchestral sections; Fingerpicking Guitar) |
| **Vocal Performance Analysis** | **Enabled by default** (auto-triggered when vocal stem energy exceeds threshold): pitch accuracy, vibrato, register/belting/falsetto, breath/phrasing, dynamics, timbre | **Conditional** (enabled automatically on vocal jazz tracks; skipped automatically on pure instrumental jazz) | Enabled automatically whenever vocals are detected |
| **Transcription & Quantization** | **MuScriptor** (`small`/`medium`) straight 16th/8th grid (`--grid 4`); vocal F0 contour extraction | **MuScriptor** (`small`/`medium`) swing/triplet-aware grid (`--grid 3`), swing-ratio estimation | Rubato tempo maps, compound/odd meters |
| **Chord & Progression Recognition** | Triads, `sus2/sus4`, `add9`, 7ths, slash chords + Pop loop/progression detector (`I–V–vi–IV`, `vi–IV–I–V`, etc.) | Extended & altered chords (`maj7`, `m7`, `9/11/13`, `#11`, `b9/#9`, `alt`, `m7b5`, `dim7`) + Jazz turnaround/progression detector (`ii–V–I`, Rhythm Changes, Blues, Backdoor) | Classical figured bass, Neapolitan, Augmented 6th; Rock power-chord riffs |
| **Theory & Performance Passes** | `KeyModePass`, `FunctionalHarmonyPass`, `ProgressionPatternPass`, `PopHookFormPass`, `ModalInterchangePass`, `MelodicContourPass`, `GrooveDensityPass`, **`VocalPerformancePass`** | `KeyCenterModulationPass`, `JazzHarmonyPass`, `ProgressionPatternPass`, `ChordScalePass`, `GuideTonePass`, `JazzFormPass`, `SwingSyncopationPass`, **`VocalPerformancePass` (if vocals)** | `CounterpointVoiceLeadingPass`, `SonataFormPass`, `GuitarRiffVoicingPass` |
| **Default Notation** | Lead sheet (Melody + Chords) in Western & Jianpu + **Guitar TAB & Chord Diagrams** (when guitar detected) | Real Book-style Lead Sheet (Melody/Solo + Jazz Chords + Swing marking) in Western, optional Jianpu & **Jazz Guitar TAB/Voicings** | Grand Staff (Piano), Multi-staff Orchestral, Fingerstyle TAB |
| **Essay & Video Focus** | Form energy arc, chorus hook, chord loops, **vocal technique & emotional delivery**, groove/production shifts | Harmonic progressions (`ii–V–I`, substitutions), chord-scales, guide tones, phrasing over changes, **vocal phrasing (if vocal jazz)** | Theme & development, counterpoint, orchestration |

### Adding a New Analyzer or Genre Later

```python
class AnalysisPass(Protocol):
    id: str
    depends_on: list[str]  # DAG ordering (e.g., ["stem_separation", "chord_recognition"])

    def should_run(self, ir: MusicalIR, profile: GenreProfile) -> bool:
        """Return False to skip conditionally (e.g., VocalPerformancePass on instrumentals)."""

    def run(self, ir: MusicalIR, profile: GenreProfile) -> PassOutput:
        """Enrich ir.theory_findings, ir.vocal_analysis, and/or measure annotations."""
```

---

## 4. Local Lightweight MIR, MuScriptor & Vocal Performance Pipeline

### 4.1 MuScriptor Integration (Audio → Quantized MIDI, MusicXML & Guitar TAB)
- **Why integrate [MuScriptor](https://github.com/muscriptor/muscriptor)?**
  - Note first that deterministic MusicXML generation does not consume LLM tokens—where MuScriptor shines is replacing a fragile patchwork of separate beat-tracking, multi-instrument transcription, quantization, and tablature heuristics with a single open, high-accuracy multi-instrument model (`muscriptor-small` at 103M params for CPU laptops; `muscriptor-medium` at 307M params for Apple Silicon MPS / laptop GPUs).
  - MuScriptor natively detects beats/barlines/tempo maps, supports straight (`--grid 4`) and triplet/swing (`--grid 3`) quantization, and outputs **`score.mid`, `score.musicxml`, per-instrument scores, AND guitar/bass tablature** directly!
  - **Pluggability & Licensing Note**: MuScriptor's code is MIT-licensed while its HuggingFace model weights are **CC BY-NC 4.0** (non-commercial, requires one-time `HF_TOKEN` login). We wrap it behind `TranscriptionRunner` with **Basic Pitch (ONNX)** + **RMVPE** as lightweight, commercial-safe fallback runners.

### 4.2 Conditional Vocal Performance Analysis (Modern Pop & Vocal Jazz)
Whenever stem separation detects an active vocal stem (RMS/VAD energy above threshold), the **`VocalPerformancePass`** runs automatically (and is skipped cleanly on pure instrumental tracks). To reconcile deep vocal criticism with **laptop-lightweight deployment**, it uses a **two-tier architecture**:

1. **Tier 1 — Local Lightweight Acoustic Vocal Analyzer (CPU/Laptop-Safe)**:
   - Runs directly on the isolated vocal stem (`vocals.wav`) using `librosa` + lightweight F0 tracking (`SwiftF0` / `RMVPE` / `pYIN`):
     - **Intonation & Pitch Contour**: Cents deviation from target notes, pitch glides/scoops, melisma/run detection.
     - **Vibrato Analysis**: Vibrato onset, rate (Hz), and extent (cents) per sustained note.
     - **Range & Register Profile**: Lowest/highest pitch, tessitura, vocal energy/spectral-tilt proxies for chest/head/belting vs. breathy/falsetto passages.
     - **Dynamics & Phrasing**: Phrase boundaries, breath points, dynamic range (LUFS/RMS contour), micro-timing (ahead/behind the beat).
2. **Tier 2 — Multimodal Vocal Critique Backend (Pluggable)**:
   - **Laptop Default (Cloud Multimodal Audio)**: Feeds the isolated vocal stem clips + Tier 1 acoustic metrics into **Gemini Multimodal Audio** (or the Antigravity agent) to analyze expressive techniques (falsetto, belting, vocal fry, riffs/runs, breath control, emotional delivery) with **zero local VRAM**.
   - **Optional [`opendilab/VocalCritic`](https://github.com/opendilab/VocalCritic) Adapter**: `VocalCritic` is a Qwen2.5-Omni-based multimodal audio model served via `vllm`, which requires high GPU VRAM and is too heavy for a standard laptop CPU. We expose a clean `VocalCriticRunner` adapter so users with a remote vLLM GPU endpoint (or a high-VRAM workstation) can plug `VocalCritic` in directly as the Tier 2 critic backend.

### 4.3 Portable Stage Caches (`.mvibe.zip`)
Every stage writes versioned artifacts into the project directory. Users can **Download Analysis Bundle (`.mvibe.zip`)** at any time and **Upload/Import** it later to continue editing, switch LLM/notation settings, or re-run only selected downstream stages:

```text
project_bundle.mvibe.zip
├── manifest.json            # App version, schema version, completed stage checksums
├── audio/                   # Optional (toggleable to keep bundle small if user keeps original file)
│   ├── source.flac
│   └── stems_meta.json      # Optional stems/ inclusion toggle
├── mir/
│   ├── muscriptor.mid
│   ├── score.musicxml       # Quantized MusicXML + TAB strings/frets
│   ├── chords.json
│   └── vocal_metrics.json   # Present when vocals detected
├── analysis.json            # Canonical IR (theory + vocal findings + progressions)
├── overrides.json           # Non-destructive user corrections
├── essay.md                 # Generated essay + citations
└── storyboard.json          # Video draft, visual focus cues & Q&A comparison segments
```

---

## 5. Canonical Musical Intermediate Representation (IR)

All stages read and write `analysis.json` paired with `score.musicxml`. Key additions include **recognized chord progressions**, **vocal performance data**, and **visual focus hints**:

```json
{
  "schema_version": "1.1",
  "metadata": {
    "title": "Example Track",
    "duration_sec": 214.5,
    "genre_profile": "modern_pop",
    "has_vocals": true,
    "bpm_global": 118.0,
    "time_signature": "4/4",
    "feel": { "type": "straight", "swing_ratio": 0.50 },
    "global_key": { "tonic": "G", "mode": "major", "confidence": 0.82 }
  },
  "timeline": {
    "beats_per_bar": 4,
    "pickup_beats": 1,
    "meter_confidence": 0.71,
    "downbeat_confidence": 0.64,
    "beats": [{ "index": 0, "time_sec": 0.35, "measure": 0, "beat_in_measure": 4, "is_downbeat": false }],
    "measures": [
      { "number": 0, "start_sec": 0.35, "end_sec": 0.86, "time_signature": "4/4", "key": "G major", "is_pickup": true },
      { "number": 1, "start_sec": 0.86, "end_sec": 2.89, "time_signature": "4/4", "key": "G major", "is_pickup": false }
    ]
  },
  "key_regions": [
    { "start_measure": 1, "end_measure": 56, "start_sec": 0.86, "end_sec": 114.2, "tonic": "G", "mode": "major", "confidence": 0.77 },
    { "start_measure": 57, "end_measure": 72, "start_sec": 114.2, "end_sec": 146.8, "tonic": "A", "mode": "major", "confidence": 0.61 }
  ],
  "sections": [
    {
      "id": "sec_chorus_1",
      "label": "Chorus 1",
      "start_measure": 17,
      "end_measure": 24,
      "start_sec": 32.8,
      "end_sec": 49.1,
      "recommended_visual_focus": "vocal_performance"
    }
  ],
  "progressions": [
    {
      "id": "prog_1",
      "label": "Pop Axis Loop (I–V–vi–IV)",
      "measure_range": [17, 20],
      "roman_sequence": ["I", "V", "vi", "IV"],
      "chord_ids": ["ch_17", "ch_18", "ch_19", "ch_20"]
    }
  ],
  "harmony": [
    {
      "id": "ch_17",
      "measure": 17,
      "beat": 1.0,
      "start_sec": 32.8,
      "end_sec": 34.8,
      "symbol": "Gadd9",
      "root": "G",
      "quality": "maj_add9",
      "pitch_classes": ["G", "B", "D", "A"],
      "roman_numeral": "I(add9)",
      "progression_id": "prog_1",
      "progression_index": 0,
      "function": "tonic",
      "recommended_scale": "G Major",
      "key_context": "G major",
      "duration_beats": 2.0,
      "bass": "G",
      "inversion": 0,
      "secondary_target": null,
      "is_continuation": false,
      "confidence": 0.74
    },
    {
      "id": "ch_17_b3",
      "measure": 17,
      "beat": 3.0,
      "symbol": "D/F#",
      "root": "D",
      "quality": "maj",
      "bass": "F#",
      "inversion": 1,
      "roman_numeral": "V⁶",
      "function": "dominant",
      "duration_beats": 2.0,
      "confidence": 0.58
    }
  ],
  "vocal_analysis": {
    "present": true,
    "range": { "low": "G3", "high": "E5", "tessitura": "D4–B4" },
    "overall_summary": {
      "pitch_accuracy_score": 0.94,
      "vibrato_avg_rate_hz": 5.4,
      "dynamic_range_db": 14.2
    },
    "events": [
      {
        "id": "voc_01",
        "measure_range": [21, 22],
        "time_range": [40.9, 44.5],
        "technique": "belted_climax_with_vibrato",
        "metrics": { "peak_pitch": "E5", "vibrato_hz": 5.8, "vibrato_cents": 42, "dynamic_db": -6.1 },
        "critique": "Clean belt into E5 opening into a controlled 5.8 Hz vibrato on the sustained chorus hook."
      }
    ]
  },
  "theory_findings": [
    {
      "id": "find_01",
      "category": "harmony",
      "type": "modal_interchange",
      "importance": 0.91,
      "measure_range": [24, 24],
      "time_range": [47.1, 49.1],
      "recommended_visual_focus": "chord_voicing",
      "summary": "Borrowed iv (Cm) from G minor adds bittersweet pull before resolving back to G.",
      "evidence": { "chords": ["C", "Cm", "G"], "roman": ["IV", "iv", "I"] }
    }
  ]
}
```

### Timeline & Harmony Fact Semantics
- **Meter & pickup**: `timeline.beats_per_bar` (currently 3 or 4; compound meters such as 6/8 are not yet modelled) and `pickup_beats` come from beat-synchronous accent analysis (harmonic novelty + low-band onsets). An anacrusis is stored as measure **0** with `is_pickup: true`, exactly like a printed score; citations `[[m.0]]` are valid only when it exists.
- **Beat-level harmony**: chords are decoded per beat with a metrically weighted Viterbi (changes are cheapest on downbeats, then mid-bar strong beats), so a bar can hold several `ChordEvent`s (`beat`, `duration_beats`; ids `ch_17`, `ch_17_b3`). A chord held across a barline is re-stated in the next bar with `is_continuation: true` so every bar shows a symbol; harmonic analyzers use `MusicalIR.harmonic_events()`, which skips continuations.
- **Bass & inversions**: `bass` + `inversion` (0 root, 1/2/3 = 3rd/5th/7th in bass) drive slash symbols (`D/F#`) and figured-bass Roman numerals (`V⁶`, `V⁶₅`, `I⁶₄`). Non-chord-tone basses (pedals) are currently reported as root position.
- **Local keys**: `key_regions` (24-key HMM over 4-bar windows with cadence refinement) record modulations; each chord's `key_context` names its local key, Roman numerals are relative to it, and applied chords carry `secondary_target` (`V7/ii`, `vii°7/V`). Moves to the relative major/minor are folded into the global key.
- **Confidence**: `global_key.confidence`, `key_regions[].confidence`, `meter_confidence`, `downbeat_confidence` and per-chord `confidence` (0–1, `null` = unknown or user-overridden). Essays and the LLM fact pack should hedge facts below ~0.4.
- **Evaluation**: `music-vibe benchmark` scores synthetic tracks with exact ground truth (including 3/4, pickup, two chords per bar, slash basses and a key change); `music-vibe evaluate --audio song.wav --chords song.lab [--beats beats.txt] [--key "Eb major"] [--key-regions keys.lab]` (or `--score song.musicxml`) scores any real annotated recording or symbolic score with `mir_eval` (MIREX chord `root`/`majmin`/`majmin_inv`/`sevenths`, beat & downbeat F-measure, weighted key score, local-key accuracy). Install with `pip install 'music-vibe[eval]'`.
- **Symbolic Score & Hybrid Input (MusicXML / MXL / MIDI)**: Projects accept `.musicxml`, `.xml`, `.mxl`, `.mid`, or `.midi` standalone (via `POST /api/projects`, `POST /api/projects/{id}/score`, or `music-vibe analyze song.musicxml`) or paired with the original audio (`score_file` / `--score` + `--audio`). In symbolic/hybrid mode, [`mir/symbolic.py`](../backend/src/music_vibe/mir/symbolic.py) extracts exact tempo maps, meter/pickup bars, rehearsal marks, explicit or note-derived beat-level chords/inversions/key regions, and all polyphonic instrument tracks (including multi-instrument exports from `https://muscriptor.kyutai.org`), while paired audio enriches vocal acoustics (vibrato, intonation, dynamics).
- **Arrangement & Orchestration (`arrangement`)**: `DemucsStemRunner` retains all separated stems (including `guitar` and `piano` under `htdemucs_6s`) in `StemBundle.stem_paths`. [`mir/arrangement.py`](../backend/src/music_vibe/mir/arrangement.py) computes per-section instrument/stem activity, entries & dropouts, density energy arc, texture labels (`sparse`/`medium`/`dense`/`breakdown`/`climax`), pitch register or spectral centroid, and accompaniment roles (`pad_sustained`, `block_comping`, `arpeggiated_comping`, `walking_bass`, `rhythmic_groove`) from audio stems, symbolic tracks, or both (`hybrid`). `ArrangementPass` emits `category="arrangement"` findings (`instrument_entry`, `texture_breakdown`, `arrangement_climax`, `comping_pattern_shift`, `register_stratification`) targeting `instrument_spotlight` visual focus.
- **Composition Passes (`form_phrase`, `motif_detection`, true NCTs & flexible loops)**: [`theory/composition.py`](../backend/src/music_vibe/theory/composition.py) adds `FormPhrasePass` (repetition-based form letters `A`/`A'`/`B`/`C`, closing cadences `PAC`/`IAC`/`HC`/`PC`/`DC`, and parallel/contrasting period & `2+2+4` sentence detection) and `MotifPass` (recurring melodic motifs, diatonic sequences, transpositions, and inversions stored in `ir.motifs`). `MelodicContourPass` judges notes against each chord's *actual* pitch classes and classifies non-chord tones (`suspension`, `anticipation`, `passing_tone`, `neighbor_tone`, `appoggiatura`, `escape_tone`, `color_tension`). `ProgressionPatternPass` detects variable-length repeating harmonic loops (2, 3, 4, 6, 8 chords with `loop_count`) and phase-independent patterns (Canon, Andalusian, ii–V–I, Aeolian, 2-chord vamps).

### Non-Destructive User Overrides (`overrides.json`)
User corrections to key, chords, progressions, or section boundaries are stored in `overrides.json` and merged cleanly on top of cached MIR output, refreshing downstream notation, essay, and video draft in seconds.

---

## 6. Multi-Format Sheet Music Engine (Western, Jianpu & Guitar TAB)

All three notation formats emit vector SVGs with deterministic `data-measure-id` and `data-note-id` attributes so both the Web UI and the 4K Remotion video highlight active notes/bars cleanly.

### 6.1 Western Staff Notation
- **Pipeline**: `MuScriptor MusicXML` + `Canonical IR` cleanup/enharmonic spelling (`music21`) → **Verovio** (SVG with exact note/measure bounding boxes) + PDF export.
- **Pop & Jazz Features**: Chord symbols (`Δ7`, `ø7`, `7alt`, `add9`), rehearsal marks, swing markings, and optional Roman numerals below the staff.

### 6.2 Numbered Musical Notation (Jianpu / 简谱)
- **Pipeline**: `Canonical IR` → `Jianpu IR` → **Custom Deterministic SVG Renderer** (shared across Web UI, PDF export, and Remotion 4K video).
- **Features**: Movable-Do headers (`1=G 4/4`, auto-updating on modulations), scale degrees `1–7`, `#`/`b` accidentals, octave dots, rhythm underlines, prolongation dashes (`-`), rests (`0`), ties/slurs, barlines, and aligned chord symbols above each beat.

### 6.3 Guitar Tablature (TAB)
- **Pipeline**:
  - **Source**: Uses MuScriptor's native fretted-instrument transcription + string/fret assignment when guitar is present, OR derives clean guitar chord-voicing / lead-melody TAB (`<technical><string>` and `<fret>` in MusicXML) from the Canonical IR.
  - **Rendering**: Rendered via **AlphaTab** (or Verovio TAB mode) into synchronized interactive SVG + PDF, including standard 6-string TAB staves, rhythmic stems, techniques (slides/bends/hammer-ons when detected), and **Pop/Jazz guitar chord diagrams** (open shapes for Pop, shell/drop-2 voicings for Jazz).

### 6.4 Flexible View Switcher
Users can switch instantaneously between **Western**, **Jianpu**, **Guitar TAB**, or **Dual Stacked View** (e.g., Western + Jianpu, or Western + Guitar TAB) in both the Web UI and the Video Draft settings.

---

## 7. Grounded Music Theory & Vocal Analysis Essay Engine

### Generation Pipeline
1. **Fact-Pack Assembly**: Build a compact, verified summary from `analysis.json` (form, progressions, harmony, melody, rhythm, and—if `has_vocals: true`—`vocal_analysis`).
2. **AI Synthesis (Antigravity Plugin OR Gemini/Claude API)**: Apply `GenreProfile.essay_rubric` + chosen depth (`Accessible`, `Intermediate`, `Deep Theory / Conservatory`).
3. **Citation & Score-Excerpt Hydration**: Validate every `[[m.X]]` citation against `analysis.json` and auto-embed clickable timestamps and inline SVG score snippets.

### Essay Structure
1. **At-a-Glance Musical Profile**: Key(s), BPM, time signature, groove/swing feel, vocal range (if vocal), form map.
2. **Form & Structural Arc**: Section-by-section breakdown of tension, contrast, and climax.
3. **Harmonic & Progression Analysis**: Recognized chord loops/turnarounds, cadences, borrowed chords (Pop), `ii–V–I` chains, tritone subs, chord-scales, and guide tones (Jazz).
4. **Melodic, Rhythmic & Guitar/Instrumental Craft**: Motifs, target notes, syncopation/swing, guitar/comping voicings.
5. **Vocal Performance Analysis *(included automatically when vocals are present)***: Pitch control & intonation, vibrato & ornaments, register transitions (chest/mix/belt/falsetto), breath & phrasing, dynamic expression, and standout vocal moments.
6. **Guided Listening Highlights**: Chronological key moments with inline score excerpts and jump-to-audio links.

---

## 8. 4K Play-Through Analysis Video, Dynamic Visualizers & Interactive Draft Studio

Video creation is split into **(1) Human-Readable Visual Draft, Timeline & Q&A Studio** and **(2) Final 4K MP4 Rendering**.

```mermaid
sequenceDiagram
    participant U as User (Web UI)
    participant API as Local Backend
    participant AI as Antigravity Plugin or Gemini/Claude
    participant SYNTH as Local FluidSynth
    participant PLAY as Remotion Player (Browser)
    participant REND as 4K Video Renderer

    API->>AI: analysis.json + vocal_analysis + genre focus rules
    AI-->>API: Initial Video Draft (scenes, visualizers, callouts)
    API-->>U: Open Human-Readable Visual Storyboard & Timeline UI
    U->>PLAY: Preview play-through live in browser
    U->>API: Ask Draft Q&A ("Why B7#11 instead of F7 at m.15?")
    API->>AI: Grounded harmonic comparison (Original A vs. Alternative B)
    AI-->>API: Comparison script + chord voicings (MIDI)
    API->>SYNTH: Render short A & B comparison audio clips locally
    SYNTH-->>API: comparison_A.wav + comparison_B.wav
    API-->>U: Insert "Pause & Compare" Q&A card on Timeline
    U->>U: Adjust visualizers, callouts, notation mode in visual UI
    U->>API: Click "Approve Draft & Render 4K MP4"
    API->>REND: Render 3840x2160 MP4 (hardware-accelerated FFmpeg)
    REND-->>U: 4K MP4 ready to watch & download
```

### 8.1 4K Play-Through Video Layout (`3840×2160` Default, 16:9)

All UI elements, staves, TAB, and visualizers are vector-rendered so **4K UHD (`3840×2160`)** output is razor-sharp (`1080p` remains available as an optional fast-export preset for older laptops).

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│  TRACK TITLE (Artist)  │ Key: G Maj │ 118 BPM │ [Intro][Verse][Chorus][Br]  │ <- Top HUD & Section Map
├────────────────────────────────────────────────────┬─────────────────────────┤
│                                                    │  DYNAMIC FOCUS PANEL    │
│   SCROLLING SHEET MUSIC                            │  (Adapts per section!)  │
│   (Western / Jianpu / Guitar TAB / Dual)           │  e.g.,                  │
│   • Beat-synced playhead                           │  • Melody Pitch Ribbon  │
│   • Active notes & bars highlighted                │  • Chord Keyboard/Fret  │
│   • Chord symbols above staff                      │  • Vocal Pitch/Vibrato  │
│                                                    │  • Groove/Tempo Wheel   │
│                                                    │  • Instrument Spotlight │
│                                                    ├─────────────────────────┤
│                                                    │ 💡 THEORY / VOCAL NOTE  │
│                                                    │ Concise timed callout   │
├────────────────────────────────────────────────────┴─────────────────────────┤
│  PROGRESSION: Pop Axis Loop (I–V–vi–IV)                                      │ <- Recognized Progression Strip
│  [ G (I) ] ──▶ [ D (V) ] ──▶ ▶ [ Em7 (vi7) · Tonic Parallel ] ◀ ──▶ [ C ]   │    (Current chord expanded!)
└──────────────────────────────────────────────────────────────────────────────┘
```

### 8.2 Dynamic Focus Visualizer Engine
Instead of a static layout, the draft generator selects the most informative **Focus Visualizer Widget** for each section based on what the analysis highlights (and users can change it per section in the visual Timeline UI):

| Visualizer Mode | When Auto-Selected | What It Displays in 4K Video |
| :--- | :--- | :--- |
| **`melody_contour`** | Memorable hooks, instrumental solos, melodic motifs | Animated pitch-contour ribbon / scrolling piano-roll highlighting scale degrees, leaps, and recurring motif shapes |
| **`chord_voicing`** | Harmonic twists, borrowed chords, jazz `ii–V–I` / substitutions | Live **virtual piano keyboard** (and optional **guitar fretboard**) lighting up the exact chord tones (`R`, `3`, `5`, `7`, `9`, `#11`) plus voice-leading arrows |
| **`rhythm_tempo`** | Syncopated grooves, swing shifts, tempo/meter changes | Circular beat/subdivision wheel, live swing-ratio meter, syncopation hit-grid, and BPM curve |
| **`vocal_performance`** | Expressive vocal phrases, chorus belts, melismas, vibrato | Real-time F0 pitch curve against target scale lines, vibrato wave indicator, dynamic loudness meter, and technique badge (e.g., *Belt → Vibrato*, *Falsetto Lift*) |
| **`instrument_spotlight`** | Walking basslines, guitar riffs, drum fills, horn solos | Stem-energy activity bars highlighting the featured instrument's isolated rhythmic/melodic contribution |

### 8.3 Recognized Chord Progression Strip (Lower-Third HUD)
Rather than showing only three disconnected boxes (`PREV | CURRENT | NEXT`), the lower-third bar displays the **entire recognized harmonic progression phrase** (typically 4 or 8 bars):
- Shows the progression name/pattern badge (e.g., *"ii–V–I–VI Turnaround"*, *"12-Bar Blues Bars 9–12"*, *"Pop I–V–vi–IV Loop"*, or *"Chromatic Descending Line"*).
- Displays every chord slot in the phrase with its chord symbol and Roman numeral, highlighting and expanding the **currently playing chord** (plus chord-scale or harmonic function tag) as the playhead steps through the progression.
- Falls back gracefully to a 4-chord sliding phrase window when a passage is non-repeating or through-composed.

### 8.4 Interactive Draft Q&A ("What-If" Audio-Visual Comparisons)
During the Draft Studio session, users can click any measure, chord, or vocal/melodic passage and ask a question—for example:
> *"Why does the song use `B7(#11)` at measure 15 instead of a normal `F7`?"* or *"Why borrow `Cm` (`iv`) instead of staying on `C` (`IV`)?"*

How the system turns that question into a video segment:
1. **Grounded Theory Explanation**: The AI (Antigravity Plugin or Gemini/Claude) analyzes the exact measure context from `analysis.json` and writes a concise comparison script + exact symbolic voicings for **Original (A)** vs. **Alternative (B)**.
2. **Local Lightweight Audio Synthesis**: Using **FluidSynth** + the MIT-licensed **MuseScore General SoundFont** (already lightweight and laptop-native), the backend renders short 2–4 bar audio examples of **Original (A)** and **Alternative (B)** in the track's tempo and key (with optional melody line on top so the listener hears the exact harmonic difference!).
3. **Pause-and-Compare Insert Segment**: A visual `Q&A Comparison` block is inserted into the video timeline at that bar. During playback, the song smoothly pauses at measure 15, switches to a **Split-Screen A vs. B Comparison Card** showing both chord keyboards/staves + voice-leading arrows + concise explanation, plays **Audio A (Original)** then **Audio B (Alternative)** with live highlights, and then seamlessly resumes the main song.

### 8.5 Human-Readable Video Draft UI (No Raw JSON Editing)
While the backend persists the draft internally as a structured `storyboard.json`, **users never need to read or edit JSON**. The Web UI presents the draft as an intuitive, human-readable **Visual Storyboard & Multi-Track Timeline**:
- **Scene Card List (Left Panel)**: Plain-English cards for each section/cue (e.g., *"m.17–24 · Chorus 1 · Focus: Vocal Performance · Progression: I–V–vi–IV"*), with dropdown pickers for **Focus Visualizer**, **Notation Mode** (`Western` / `Jianpu` / `Guitar TAB` / `Dual`), and editable callout text.
- **Interactive Q&A Prompt Bar**: Click any bar → ask *"Why this chord instead of X?"* → preview the generated **Pause & Compare A/B segment** immediately in the player.
- **Multi-Track Visual Timeline (Bottom Panel)**: Waveform + Measure Ruler, Sections Track, Chord Progressions Track, Visual Focus Track, Theory/Vocal Callouts Track, and Q&A Comparison Inserts—all drag-and-drop editable.
- **Raw JSON / Export**: Tucked away inside an optional *"Developer / Advanced"* drawer for power users.

---

## 9. Web UI Design & User Flows

1. **Home / Upload & Import Workspace**
   - Drag-and-drop audio upload (`.mp3`, `.wav`, `.flac`, `.m4a`) **or** **Import Saved Bundle (`.mvibe.zip`)** to resume a previous session immediately.
   - Select Genre (`Auto-detect`, `Modern Pop`, `Jazz`), AI Mode (`Antigravity Plugin` / `Gemini API` / `Claude API`), and default notation preferences.
2. **Live Pipeline Progress Screen**
   - Stage stepper (`Audio Prep` → `Stems & Vocal Check` → `MuScriptor Transcription` → `Chords & Progressions` → `Theory & Vocal Analysis` → `Sheet Music & Essay` → `Video Draft`) with real-time SSE status, memory-safe sequential indicator, and a **"Download Stage Cache (`.mvibe.zip`)"** button available as soon as MIR finishes.
3. **Analysis Studio (Persistent Audio Player + 3 Tabs)**
   - **Tab 1 — Sheet Music**: Instant switcher for **Western**, **Jianpu**, **Guitar TAB**, and **Dual View**; click-to-seek playback; inline **"Quick Fix"** overrides (key, chords, progressions, sections); export `PDF` / `MusicXML` / `MIDI` / `TAB`.
   - **Tab 2 — Theory & Vocal Essay**: Structured interactive reader with embedded SVG score excerpts, dedicated **Vocal Performance** section (for vocal tracks), clickable `[m.21 · 0:41]` jump links, depth selector, and `Markdown` / `PDF` export.
   - **Tab 3 — Video Draft & Timeline Studio**: Live Remotion preview + human-readable Scene Cards + Multi-Track Timeline + **"Ask a Question (A/B Comparison)"** panel + Resolution selector (**4K UHD default**, `1080p` fast option) → **"Approve Draft & Render 4K MP4"**.

---

## 10. Concrete Tech Stack & API Surface (Laptop-Aligned)

### Tech Stack

| Layer | Technology | Laptop-First Rationale |
| :--- | :--- | :--- |
| **Frontend Web UI** | **Next.js (App Router) + TypeScript + Tailwind CSS + Zustand** | Snappy local web UI; native Remotion Player & SVG score integration |
| **Local Backend & Queue** | **FastAPI (Python 3.12)** + **SSE** + **SQLite (WAL) + Embedded Worker (`ProcessPoolExecutor` / Huey-SQLite)** | Zero external DB/broker daemons (no Postgres/Redis/Docker required on a laptop) |
| **Local Python MIR** | `ffmpeg`, `demucs` (`htdemucs`), **MuScriptor** (`small` 103M CPU / `medium` 307M MPS/GPU), `allin1`/chord recognizer, `librosa`/`SwiftF0` (vocal acoustics) | Sequential load/unload keeps peak RAM ≤ 4–6 GB; abstracted behind `MIRRunner` for optional future Cloud GPU offload |
| **Symbolic & Audio Synth** | `music21`, `pretty_midi`, **FluidSynth + MuseScore General SoundFont** | Zero-token deterministic theory + fast local A/B audio synthesis for Q&A comparisons |
| **Sheet Music Rendering** | **Verovio** (Western SVG), **Custom Jianpu SVG Renderer**, **AlphaTab / Verovio TAB** (Guitar TAB) | Lightweight vector SVGs with exact note/measure IDs for UI & 4K video sync |
| **AI Backend (Dual Mode)** | **Antigravity Plugin + Local MCP Server** *or* **Gemini** (`google-genai`, text + multimodal vocal audio) & **Claude** (`anthropic`); optional remote **`VocalCritic`** (`vllm`) adapter | Zero local LLM memory footprint; works natively with Antigravity (no separate API key) or standalone with Gemini/Claude |
| **4K Video Engine** | **Remotion** (`@remotion/player` + `@remotion/renderer`) + **Hardware-Accelerated `ffmpeg`** | Vector-sharp **4K UHD (`3840×2160`)** default output; smooth low-res browser preview; hardware encoding (`VideoToolbox`/`NVENC`/`VAAPI`) keeps laptop renders fast |

### Core API & MCP Surface

```text
# Project & Portable Cache Bundles
POST   /api/projects                          # Upload audio + create project
POST   /api/projects/import                   # Upload saved .mvibe.zip bundle to resume/re-analyze
GET    /api/projects/{id}/bundle              # Download portable .mvibe.zip cache bundle (with/without stems)
POST   /api/projects/{id}/analyze             # Trigger or resume pipeline from any cached stage
GET    /api/projects/{id}/events              # SSE stream of pipeline & 4K render progress

# Analysis, Overrides & Sheet Music
GET    /api/projects/{id}/analysis            # Fetch Canonical IR (theory + progressions + motifs + arrangement + vocal_analysis)
PATCH  /api/projects/{id}/overrides           # Save user fixes (key/bpm/meter/pickup/downbeat/key_regions/chords+splits/sections; ?merge=true) & re-derive
GET    /api/projects/{id}/sheet-music         # Fetch Western SVG, Jianpu SVG, Guitar TAB SVG, MusicXML, or PDF

# Essay & Video Draft Studio
GET    /api/projects/{id}/essay               # Fetch theory & vocal or composition & arrangement essay
POST   /api/projects/{id}/essay/regenerate    # Regenerate essay (style: listening | composition_arrangement)
GET    /api/projects/{id}/video/draft         # Fetch visual storyboard data for Timeline UI
PUT    /api/projects/{id}/video/draft         # Save Timeline UI edits (scenes, visualizers, callouts)
POST   /api/projects/{id}/video/draft/qa      # Ask a "what-if" question (chord_swap | voicing | bass_line | rhythm | re_orchestration) -> A/B audio + insert
POST   /api/projects/{id}/video/render        # Approve draft & render MP4 (default 4K UHD; optional 1080p)
GET    /api/projects/{id}/video/download      # Stream / download rendered MP4

# Local MCP Server (`music-vibe-mcp` — 10 tools for Antigravity Plugin)
list_projects                                 # List local projects & cached stages
get_analysis_ir                               # Fetch full Canonical IR (analysis.json)
get_essay_rubric                              # Fetch listening or composition_arrangement rubric + verified fact pack (en/zh)
save_essay                                    # Validate [[m.X]] citations and persist grounded essay
save_storyboard                               # Validate readability budget and persist 4K StoryboardDraft
add_qa_comparison                             # Synthesize A/B audio for chord_swap, voicing, bass_line, rhythm, or re_orchestration what-ifs
query_notes                                   # Query bar-range notes, overlapping beat-level chords & NCT classifications
get_arrangement_section                       # Inspect per-section layers, entries/dropouts, density, texture, roles, motifs & available stems
export_audio_excerpt                          # Slice mix or stem WAV excerpt (or synthesize symbolic IR) + RMS/peak/centroid diagnostics
apply_overrides                               # Apply/merge non-destructive fact overrides and immediately re-run theory passes
```

---

## 11. Key Technical Risks & Mitigations

| Risk | Why It Matters | Mitigation |
| :--- | :--- | :--- |
| **Laptop RAM / CPU Bottlenecks** | Running Demucs, MuScriptor, Vocal models, and 4K video concurrently would overwhelm a laptop. | **Strict sequential execution** with explicit model teardown (`gc.collect()` / `torch.cuda/mps.empty_cache()`), `muscriptor-small` CPU default, SQLite single-process deployment, and portable `.mvibe.zip` caches so MIR only runs once. |
| **VocalCritic Hardware Footprint** | `opendilab/VocalCritic` (Qwen2.5-Omni via `vllm`) requires high GPU VRAM unsuitable for most laptops. | Two-tier vocal pipeline: local lightweight acoustic metrics (`librosa`/F0/vibrato) + **Gemini Multimodal Audio** (or Antigravity) by default on laptops, while preserving a pluggable **`VocalCriticRunner`** adapter for remote GPU / workstation setups. |
| **4K Rendering Speed on Laptops** | Rendering `3840×2160` frames in software can be slow. | Vector-first Remotion compositions, bounded Chromium concurrency, **hardware-accelerated FFmpeg encoding** (`VideoToolbox`/`NVENC`/`VAAPI`), live low-res preview during draft review, and an optional `1080p` quick-export toggle. |
| **Jazz Chord & Progression Accuracy** | Simple triad detectors miss extended/altered jazz voicings (`m9`, `7#11`, `7alt`). | Large-vocabulary chord recognizer + bass/comping stem validation + pattern-matching progression detector + one-click inline chord overrides in the Web UI. |
| **MuScriptor Weight License (CC BY-NC 4.0)** | MuScriptor weights are non-commercial only. | Wrap MuScriptor behind `TranscriptionRunner` with commercial-safe fallbacks (**Basic Pitch ONNX** + **RMVPE**) selectable via config. |
| **LLM Hallucinations** | Unconstrained LLMs invent bar numbers, chords, or vocal timestamps. | Pass verified `analysis.json` as strict ground truth; validate every `[[m.X]]` citation programmatically before rendering in the Essay or Video. |

---

## 12. Proposed Repository Structure

```text
music_vibe/
├── .agents/plugins/music-vibe/       # Native Antigravity Plugin (zero separate LLM API key mode)
│   ├── plugin.json
│   ├── mcp_config.json               # Connects Antigravity to local music-vibe-mcp server
│   ├── rules/AGENTS.md               # Grounding & music-theory citation rules
│   └── skills/music-theory-analysis/
│       └── SKILL.md                  # End-to-end analysis, essay, storyboard & Q&A skill
├── backend/
│   ├── pyproject.toml
│   └── src/music_vibe/
│       ├── cli.py                    # Single-command laptop launcher (`music-vibe start`)
│       ├── api/                      # FastAPI routes, schemas, SSE events
│       ├── mcp/                      # Local MCP server exposing pipeline tools to Antigravity
│       ├── core/                     # SQLite job runner, sequential memory manager, .mvibe.zip bundler
│       ├── profiles/                 # GenreProfile registry (pop.py, jazz.py, base.py)
│       ├── mir/                      # Local MIR runners (demucs, muscriptor, chords, vocal_acoustics)
│       ├── theory/                   # Canonical IR, ProgressionDetector, AnalyzerRegistry, VocalPerformancePass
│       ├── notation/                 # MusicXML builder, Verovio (Western), Jianpu SVG, Guitar TAB
│       ├── synth/                    # Local FluidSynth A/B audio generator for Draft Q&A comparisons
│       ├── llm/                      # Pluggable LLMProvider (gemini.py, claude.py, vocal_critic.py)
│       ├── essay/                    # Grounded theory + vocal essay generator & citation validator
│       └── storyboard/               # Auto-storyboard, visual focus selector & Q&A insert generator
├── frontend/                         # Next.js Web UI
│   ├── src/app/                      # Pages: Dashboard/Import, Project Studio
│   ├── src/components/
│   │   ├── sheet-music/              # Western / Jianpu / Guitar TAB / Dual viewer + overrides
│   │   ├── essay/                    # Interactive theory & vocal essay reader
│   │   ├── timeline/                 # Human-readable Scene Cards, Multi-Track Timeline & Q&A Prompt UI
│   │   └── player/                   # Persistent synced audio controller
│   └── src/remotion/                 # Shared 4K Remotion compositions & Dynamic Focus Visualizers
└── docs/
    └── DESIGN.md                     # This design document
```

---

## 13. Phased Implementation Plan

1. **Phase 1 — Laptop-First Foundation & Extensible Core**: Set up monorepo, single-command launcher (`music-vibe start`), SQLite + embedded worker, Canonical IR v1.1 schema, `GenreProfileRegistry` + `AnalyzerRegistry`, portable `.mvibe.zip` stage bundler, and `LLMProvider` (Gemini/Claude) + Antigravity Plugin/MCP skeleton.
2. **Phase 2 — Local MIR, MuScriptor, Pop/Jazz Theory & Vocal Performance**: Integrate sequential local Demucs, **MuScriptor** (`small`/`medium` + Basic Pitch fallback), chord + **progression recognition**, Pop & Jazz theory passes, conditional **`VocalPerformancePass`** (local acoustics + Gemini multimodal / optional `VocalCritic` adapter), and overrides API.
3. **Phase 3 — Multi-Format Sheet Music Engine & UI**: Build Western SVG (Verovio), custom **Jianpu SVG**, and **Guitar TAB** (AlphaTab/Verovio TAB) renderers with note/measure sync IDs; ship the interactive **Sheet Music Tab** with inline fixes and exports.
4. **Phase 4 — Grounded Theory & Vocal Essay Engine**: Wire up Antigravity Plugin/MCP mode + Gemini/Claude adapters, Pop/Jazz/Vocal rubrics, citation validator, embedded SVG excerpts, and Markdown/PDF export.
5. **Phase 5 — 4K Video Studio, Dynamic Visualizers & Draft Q&A Comparisons**: Build the **4K UHD (`3840×2160`)** Remotion composition, Recognized Progression Strip, **5 Dynamic Focus Visualizers** (melody, chords, rhythm, vocals, instruments), human-readable **Visual Storyboard & Timeline UI**, **FluidSynth Q&A A/B Comparison generator**, and hardware-accelerated 4K MP4 export.
6. **Phase 6 — Laptop Benchmarking & Extensibility Verification**: Profile RAM/speed on real Pop & Jazz tracks on a laptop, tune accuracy, and add a third starter profile (e.g., `solo_piano` or `rnb`) to verify plugin extensibility.
