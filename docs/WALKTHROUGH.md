# Music Vibe — End-to-End Web UI Walkthrough

Live browser verification run on **Golden Hour Pop Demo** (a 16-second G major, 120 BPM Pop Axis progression `G → D → Em → C` with a 5.5 Hz vibrato lead vocal), exercising the full laptop stack from audio upload through local Python MIR, multi-format sheet music, grounded theory & vocal performance essay, and the 4K Remotion Video Studio with synthesized Q&A Pause-and-Compare audio-visual inserts.

---

## 1. Tab 1 — Multi-Format Sheet Music & Harmony

Recognized **Pop Axis Loop (`I–V–vi–IV`)**, synced audio playback bar, instant format switching across **Western Staff (Verovio)**, **Jianpu (简谱)**, **Guitar TAB** (with chord diagrams), and **Dual Stacked Views**, plus one-click `PDF / Print`, `SVG`, `MusicXML`, and `MIDI` exports.

![Tab 1 — Sheet Music & Harmony](images/walkthrough/walkthrough_sheet_music.png)

---

## 2. Tab 2 — Grounded Theory & Vocal Essay Reader

Programmatically verified `10/10` measure citations (`0` invalid), clickable `[m.X · 0:XX]` jump-to-audio badges, inline movable-do **Jianpu SVG score excerpts** with direct audio preview, and automatic **Vocal Performance Analysis** (`5.5 Hz` vibrato, `82%` intonation, `G2–D4` range).

![Tab 2 — Theory & Vocal Essay Reader](images/walkthrough/walkthrough_essay_reader.png)

---

## 3. Tab 3 — 4K Remotion Video Studio & Multi-Track Timeline

Live `3840×2160 @ 30fps` vector Remotion play-through preview with scrolling Dual sheet music, **Dynamic Focus Vocal Performance HUD** (live vibrato waveform, intonation, vibrato Hz, and dynamics), **Recognized Progression Strip**, `Readability OK` pacing badge, and the clickable 4-track visual storyboard timeline.

![Tab 3 — 4K Video Draft & Timeline Studio](images/walkthrough/walkthrough_video_studio.png)

---

## 4. Draft Q&A — Pause-and-Compare Split-Screen ("What-If" A/B Comparison)

Asking *"Why use C major here instead of a borrowed Cm chord?"* synthesizes local **Original (A)** and **Alternative (B)** audio clips in the track's tempo and splices a **Pause & Compare** split-screen overlay with dual live virtual piano keyboards directly into the 4K play-through timeline (`0:28` total with `+1 Q&A insert`).

![Tab 3 — Draft Q&A Pause & Compare Overlay](images/walkthrough/walkthrough_qa_compare.png)

---

## Verified Pipeline Summary

| Area | Observed Result |
| :--- | :--- |
| **Header & Profiles** | `Laptop Mode · antigravity · 3 profiles` (`Modern Pop`, `Jazz`, `R&B / Neo-Soul`) |
| **Pipeline Execution** | Completed `4/4 stages` (`Local MIR & Stems`, `Theory & Vocal`, `Grounded Essay`, `4K Video Draft`) → `draft_ready` |
| **Detected Key & Progression** | `G major · 118 BPM · 4/4` — Recognized `Pop Axis Loop (I–V–vi–IV)`: `G (I) → D (V) → Em (vi) → C (IV)` |
| **Vocal Performance Analysis** | Active (`local_acoustics`): `5.5 Hz` average vibrato, `82%` intonation, `G2–D4` range |
| **Tab 1 — Sheet Music** | Crisp SVG switching across `Western`, `Jianpu (简谱)`, `Guitar TAB` (4 chord diagrams), and `Dual: Western + Jianpu` (Verovio 6.4.1 + Jianpu SVG) |
| **Tab 2 — Theory & Vocal Essay** | `10/10 bar citations verified` (`0` invalid), 7-section ToC, clickable `[m.X · 0:XX]` jump badges, inline Jianpu SVG excerpts, dedicated Vocal Performance section |
| **Tab 3 — 4K Video Studio & Q&A** | Live `3840×2160 @ 30fps` Remotion Player, `Readability OK` badge, 4-track timeline, Q&A A/B generator (`Original A: G` vs `Alternative B: Cm`) with `Hear A / Hear B` audio clips and Pause-and-Compare split-screen preview |

## Runtime Fixes Verified During Walkthrough

1. **Same-Origin `/api/*` Proxy (`frontend/next.config.ts`, `frontend/src/lib/api.ts`, `frontend/src/components/StudioApp.tsx`, `backend/src/music_vibe/api/app.py`)**: Proxies `/api/:path*` same-origin through Next.js rewrites to the local FastAPI backend and adds a lightweight fallback poll alongside SSE, eliminating cross-origin CORS and Remotion `<Audio>` blocks across `localhost`, `127.0.0.1`, and port-forwarded setups.
2. **Pre-Downbeat `activeChord` Clamping (`frontend/src/remotion/MusicVibeComposition.tsx`)**: Clamps `musicSec < harmony[0].start_sec` to measure 1 (`harmony[0]`) so frame 0 always highlights measure 1 cleanly instead of falling back to the final measure.
