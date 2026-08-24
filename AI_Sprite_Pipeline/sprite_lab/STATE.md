# Sprite lab state

phase: keep
round: 1
default_sample: even

## Round 1

- `even`: composite=0.881 pass=True loop=0.935 post_jitter=0.212
- `delta`: composite=0.881 pass=True loop=0.935 post_jitter=0.213
- `loop`: composite=0.735 pass=True loop=0.952 post_jitter=0.251

Best score this round: `even`. Documented default: `even` (promote only if composite is >= even + 0.03). Re-run `python convert.py lab` after changing extract/register code.

Round 1 is complete. To start round 2, set `phase: propose` and follow `RESUME.md`. Sampling is settled; a useful next axis is registration (`feet` vs a planted-foot joint) or a real AI-clip fixture.
