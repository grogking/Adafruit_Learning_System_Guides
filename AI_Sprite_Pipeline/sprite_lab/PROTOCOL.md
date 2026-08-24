# Sprite lab protocol

See [../AGENTS.md](../AGENTS.md).

Phases: `propose` → `implement` → `evaluate` → `keep`.

The keeper never polls. After a phase it commits and either stops or waits
for a one-shot timer whose prompt is `RESUME.md`.

Round 1 experiments (implemented in `convert.py lab`):

| ID | Method | Isolated variable |
| --- | --- | --- |
| R001-even | 8 uniform-time frames, full cleanup | Baseline |
| R001-delta | 8 frames at equal cumulative motion | Sampling vs even |
| R001-loop | period detection, then even sample inside the period | Loop crop vs even |

Cleanup (chroma, feet-lock, 16-color BMP3) is shared. Sampling is the axis.
