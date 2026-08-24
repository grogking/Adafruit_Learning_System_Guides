# R001-A — Uniform temporal subsample (baseline)

**Hypothesis:** Equal time spacing is a strong, cheap default on a *synthetic* loop (constant gait). Establishes the score floor.

**Method (implement this, not a variant):**
1. Decode GIF → all frames, convert RGBA.
2. Target **8** frames: indices `round(i * (N-1) / 7)` for i=0..7.
3. Tight bounding box of non-background (corner-sample background ±8 RGB), pad to even square, center each sprite in a shared `tile_w x tile_h`.
4. Pack **4×2** PNG spritesheet. Do **not** quantize. Do **not** stabilize beyond bbox.

**Why first:** Need a baseline before clever sampling can be claimed as a win.

**Expected failure mode:** Jitter if bbox size changes per frame; leftover near-dupes if GIF delay is uneven (should be even here).

**Fingerprint:** `uniform-time-subsample`
