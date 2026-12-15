# Music Vibe — Laptop Benchmark & Accuracy Report

- **Platform**: `Linux 6.18.65 (x86_64)`
- **Python**: `3.12.16`
- **Peak Process RSS**: `535.7 MiB` (Laptop Budget ≤ `4.0 GiB` — PASS)

## Stage Runtime & Memory Profile

| Scenario | Profile | Audio | MIR | Theory | 4x Sheet SVG | Essay + Excerpts | Storyboard + A/B Synth | Total | Peak Heap | Peak RSS |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Pop Axis Vocal (G Major · 120 BPM) | `modern_pop` | 16.0s | 18.66s | 0.004s | 0.76s | 0.02s | 0.52s | **19.96s** | 90.5 MiB | 422.8 MiB |
| Jazz Turnaround Instrumental (Bb Major · 128 BPM) | `jazz` | 15.0s | 9.44s | 0.002s | 0.80s | 0.01s | 0.51s | **10.76s** | 39.2 MiB | 431.2 MiB |
| R&B / Neo-Soul Walkdown (Eb Major · 92 BPM) | `rnb_neosoul` | 20.9s | 11.17s | 0.002s | 0.88s | 0.02s | 0.79s | **12.86s** | 54.6 MiB | 446.7 MiB |
| Pop Two Chords per Bar + Slash Bass (D Major · 100 BPM) | `modern_pop` | 19.2s | 10.32s | 0.003s | 1.07s | 0.03s | 0.67s | **12.10s** | 50.2 MiB | 446.7 MiB |
| Waltz in 3/4 (F Major · 138 BPM) | `modern_pop` | 20.9s | 11.41s | 0.002s | 1.15s | 0.02s | 0.51s | **13.09s** | 54.6 MiB | 448.1 MiB |
| Ballad with 1-Beat Pickup (G Major · 96 BPM) | `modern_pop` | 20.6s | 11.25s | 0.002s | 0.77s | 0.02s | 0.64s | **12.68s** | 54.0 MiB | 448.1 MiB |
| Secondary Dominants + Final Chorus Up a Step (C → D Major · 120 BPM) | `modern_pop` | 48.0s | 23.98s | 0.005s | 1.70s | 0.03s | 0.53s | **26.23s** | 125.4 MiB | 535.7 MiB |

## Musical & Grounding Accuracy

| Scenario | BPM (Det / GT) | Key (Det / GT) | Chord Root Acc | Vocals | Vibrato | Invalid Citations | Storyboard OK | Findings |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Pop Axis Vocal (G Major · 120 BPM) | 117.5 / 120.0 | G major / G major (✓) | 98% | PASS | 5.55 Hz | 0 | PASS | 8 |
| Jazz Turnaround Instrumental (Bb Major · 128 BPM) | 129.2 / 128.0 | Bb major / Bb major (✓) | 98% | PASS | — | 0 | PASS | 4 |
| R&B / Neo-Soul Walkdown (Eb Major · 92 BPM) | 92.3 / 92.0 | Eb major / Eb major (✓) | 99% | PASS | 5.20 Hz | 0 | PASS | 8 |
| Pop Two Chords per Bar + Slash Bass (D Major · 100 BPM) | 99.4 / 100.0 | D major / D major (✓) | 98% | MISMATCH (True) | 4.26 Hz | 0 | PASS | 8 |
| Waltz in 3/4 (F Major · 138 BPM) | 136.0 / 138.0 | F major / F major (✓) | 100% | MISMATCH (True) | 0.00 Hz | 0 | PASS | 5 |
| Ballad with 1-Beat Pickup (G Major · 96 BPM) | 95.7 / 96.0 | G major / G major (✓) | 99% | PASS | 5.41 Hz | 0 | PASS | 9 |
| Secondary Dominants + Final Chorus Up a Step (C → D Major · 120 BPM) | 117.5 / 120.0 | C major / C major (✓) | 98% | MISMATCH (True) | 0.00 Hz | 0 | PASS | 9 |

## Timeline & Harmony Facts (mir_eval, duration-weighted)

Chord metrics follow MIREX conventions (`majmin_inv` also requires the correct bass / inversion). Beat/downbeat use F-measure (±70 ms). Key uses the MIREX weighted score; key-region accuracy is the fraction of time whose detected *local* key matches the reference.

| Scenario | Meter (Det / GT) | Pickup (Det / GT) | Beat F | Downbeat F | Root | MajMin | MajMin+Inv | Sevenths | Key Score | Key Regions |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| Pop Axis Vocal (G Major · 120 BPM) | 4/4 / 4/4 (✓) | 0 / 0 (✓) | 1.00 | 1.00 | 98% | 99% | 99% | 99% | 1.00 | — |
| Jazz Turnaround Instrumental (Bb Major · 128 BPM) | 4/4 / 4/4 (✓) | 0 / 0 (✓) | 1.00 | 1.00 | 98% | 98% | 98% | 25% | 1.00 | — |
| R&B / Neo-Soul Walkdown (Eb Major · 92 BPM) | 4/4 / 4/4 (✓) | 0 / 0 (✓) | 1.00 | 1.00 | 99% | 99% | 99% | 99% | 1.00 | — |
| Pop Two Chords per Bar + Slash Bass (D Major · 100 BPM) | 4/4 / 4/4 (✓) | 0 / 0 (✓) | 1.00 | 1.00 | 98% | 98% | 98% | 98% | 1.00 | — |
| Waltz in 3/4 (F Major · 138 BPM) | 3/4 / 3/4 (✓) | 0 / 0 (✓) | 1.00 | 1.00 | 100% | 99% | 99% | 99% | 1.00 | — |
| Ballad with 1-Beat Pickup (G Major · 96 BPM) | 4/4 / 4/4 (✓) | 1 / 1 (✓) | 1.00 | 1.00 | 99% | 96% | 96% | 96% | 1.00 | — |
| Secondary Dominants + Final Chorus Up a Step (C → D Major · 120 BPM) | 4/4 / 4/4 (✓) | 0 / 0 (✓) | 1.00 | 1.00 | 98% | 98% | 98% | 98% | 1.00 | 96% (m.1-15 C major | m.16-24 D major) |
