# Music Vibe — Laptop Benchmark & Accuracy Report

- **Platform**: `Linux 6.18.65 (x86_64)`
- **Python**: `3.12.16`
- **Peak Process RSS**: `445.9 MiB` (Laptop Budget ≤ `4.0 GiB` — PASS)

## Stage Runtime & Memory Profile

| Scenario | Profile | Audio | MIR | Theory | 4x Sheet SVG | Essay + Excerpts | Storyboard + A/B Synth | Total | Peak Heap | Peak RSS |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Pop Axis Vocal (G Major · 120 BPM) | `modern_pop` | 16.0s | 16.12s | 0.003s | 0.72s | 0.02s | 0.47s | **17.33s** | 90.6 MiB | 422.9 MiB |
| Jazz Turnaround Instrumental (Bb Major · 128 BPM) | `jazz` | 15.0s | 6.49s | 0.002s | 0.91s | 0.03s | 0.63s | **8.06s** | 39.2 MiB | 430.3 MiB |
| R&B / Neo-Soul Walkdown (Eb Major · 92 BPM) | `rnb_neosoul` | 20.9s | 8.21s | 0.002s | 0.87s | 0.02s | 0.73s | **9.84s** | 54.6 MiB | 445.9 MiB |

## Musical & Grounding Accuracy

| Scenario | BPM (Det / GT) | Key (Det / GT) | Chord Root Acc | Vocals | Vibrato | Invalid Citations | Storyboard OK | Findings |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Pop Axis Vocal (G Major · 120 BPM) | 117.5 / 120.0 | G major / G major (✓) | 100% | PASS | 5.55 Hz | 0 | PASS | 8 |
| Jazz Turnaround Instrumental (Bb Major · 128 BPM) | 129.2 / 128.0 | Bb major / Bb major (✓) | 100% | PASS | — | 0 | PASS | 4 |
| R&B / Neo-Soul Walkdown (Eb Major · 92 BPM) | 92.3 / 92.0 | Eb major / Eb major (✓) | 100% | PASS | 5.20 Hz | 0 | PASS | 8 |
