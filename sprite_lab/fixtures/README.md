# Fixtures

Round 1 uses **one** synthetic looping walk GIF so metrics are automatic and reproducible.

## Generate if missing

`fixtures/walk_cycle_synth.gif` is not vendored (binary). Implementers generate it once, then hash it into `MANIFEST.json`.

Spec (must match exactly):

- Canvas 64×64, 24 frames, delay 6/100s, loop forever.
- Flat background RGB `(40, 180, 80)` (chroma-keyable).
- Character: dark-blue 12×12 body square; two black 3×8 legs.
- Walk: body bob `y = 28 + round(2*sin(2π f/24))`; legs ±`6*sin(2π f/24)` in x about body center `(32, 28)`.
- Frame 0 == a perfect loop with frame 24 (i.e. `f=0` pose).

Write `fixtures/MANIFEST.json`:

```json
{"file": "walk_cycle_synth.gif", "sha256": "<hex>", "frames": 24, "w": 64, "h": 64}
```

Optional gold (`walk_cycle_gold/`): the 8 uniform-time poses, centroid-centered, 16-color, for overlay debug — **not** required for scoring.
