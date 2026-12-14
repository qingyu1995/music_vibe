# Music Vibe — Antigravity Mobile & Chat Workflow Guide

This guide explains how to analyze songs, input your own listening thoughts and music theory questions, review drafts, and generate sheet music, essays, and 4K play-through videos from the **Antigravity mobile app** (or any cloud chat session connected to this project)—without needing to run a local browser UI.

---

## 1. Quick-Start Prompt for a New Song

Start a new conversation in the **Music Vibe** project, attach your audio file (`.mp3`, `.wav`, `.flac`, or `.m4a`)—or a saved `.mvibe.zip` stage cache—and paste:

```text
Analyze this attached song using Music Vibe (`qingyu1995/music_vibe`).
- Title: <Song Title>
- Genre: <Modern Pop | Jazz | R&B / Neo-Soul | Auto-detect>
- Preferred Sheet Music: <Dual Western + Jianpu | Western | Jianpu | Guitar TAB | Dual Western + TAB>
- Essay Depth: <Accessible | Intermediate | Deep Theory>
- My thoughts & focus areas for the essay: <e.g., Pay special attention to the chorus vocal belt, why the bridge feels nostalgic, and the guitar voicings>
- Questions for the video (Pause & Compare A/B): <e.g., Why does the pre-chorus resolve to that borrowed chord instead of a normal IV chord?>

Workflow:
1. Run the local MIR, theory, and vocal analysis pipeline and share a quick summary of detected key, BPM, chords, progressions, and vocal metrics so I can confirm or override anything first.
2. Generate the multi-format sheet music (SVGs + MusicXML/MIDI + printable PDF HTML) and the grounded theory & vocal essay (citing [[m.X]] bars).
3. Show me the human-readable video draft & timeline (scenes, visualizers, callouts, and Q&A A/B inserts) for review BEFORE rendering the final video.
```

---

## 2. How to Input Your Thoughts & Questions on Mobile

Because mobile sessions use conversational review rather than a local `localhost` browser window, you can guide both the **Essay** and the **4K Analysis Video** in two simple stages:

### Stage A — Share Initial Impressions Up Front
Include anything you already notice about the track in your first message (timestamps, emotional shifts, vocal ornaments, favorite chord changes). Music Vibe feeds these directly into:
- The essay generator's `custom_focus` prompt (while keeping every bar citation strictly grounded in verified `analysis.json`).
- Timed theory & vocal callouts on the video storyboard timeline.

> **Tip:** If you have rough ideas and want the agent to draw out what you hear before writing the essay or video draft, ask to run an interactive Q&A (or use `/grill-me`) right after uploading the audio.

### Stage B — Iterate Conversationally After Reviewing the Draft

Once the agent replies with the detected key/chords summary, essay, and visual storyboard table, reply in plain English to steer any deliverable before final rendering:

#### Refine the Theory & Vocal Essay
> *"Regenerate the essay at Deep Theory depth, expand the vocal vibrato and register transition breakdown in the chorus, and include my note that the verse stays intentionally sparse before m.17."*

#### Apply Non-Destructive Overrides (Skip Re-Running MIR)
> *"At m.15 the chord should be `B7(#11)` instead of `B7`, and the key is Bb major. Save that override and refresh the sheet music, essay, and video draft."*

#### Add "What-If" Q&A Pause-and-Compare Video Inserts
> *"At m.24, add a Pause-and-Compare Q&A insert asking: 'Why borrow `Cm` (iv) instead of staying on `C` (IV)?' Synthesize the Original (A) vs. Alternative (B) audio clips and show me the updated timeline."*

#### Customize Video Scenes, Visualizers & Notation Modes
Available **Dynamic Focus Visualizers**:
- `melody_contour` — animated pitch contour ribbon & Jianpu scale degrees
- `chord_voicing` — live 2-octave virtual piano keyboard + guitar fretboard chord-tone map
- `rhythm_tempo` — circular beat wheel & swing-ratio gauge
- `vocal_performance` — vibrato wave, intonation, dynamic range & technique HUD *(auto-enabled on vocal tracks)*
- `instrument_spotlight` — multi-stem activity bars & Guitar TAB spotlight

Example edit prompt:
> *"Switch Chorus 1 to `vocal_performance` focus with `Dual: Western + Jianpu`, switch the Bridge to `chord_voicing` with `Guitar TAB`, and shorten callout 2 so it fits cleanly."*

#### Approve Draft & Export Final Deliverables
> *"The draft looks great—render the video (`4K UHD 3840x2160` or `1080p` fast export) and package the `.mvibe.zip` cache bundle, sheet music exports, essay Markdown/PDF HTML, and rendered MP4."*

---

## 3. Resuming Sessions Across Mobile & Laptop (`.mvibe.zip`)

Music Vibe supports **portable stage cache bundles (`.mvibe.zip`)** containing `analysis.json`, `overrides.json`, `score.musicxml`, `essay.md`, `storyboard.json`, synthesized Q&A audio clips, and optional source audio:

- **On Mobile → Continue Later**: Ask the agent to save/export the session's `.mvibe.zip` bundle. In a future mobile conversation, attach that `.mvibe.zip` instead of re-uploading raw audio to iterate on essays, callouts, or Q&A inserts in seconds without re-running audio MIR.
- **On Your Laptop → Full Interactive Studio UI**: Import that same `.mvibe.zip` into the local Web UI (`uv run music-vibe start`) for live synced audio playback, interactive sheet music clicking, drag-and-scrub Multi-Track Timeline editing, and instant Remotion 4K preview. See [docs/WALKTHROUGH.md](WALKTHROUGH.md) for a visual tour of the Studio UI.
