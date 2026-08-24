# R001-C — Chroma-key + centroid stabilize + 16-color quantize

**Hypothesis:** Most sprite-sheet pain is background leak, bob, and huge palettes — not picking the “wrong” frame. Classic cleanup will beat A/B on `jitter` and `palette_size` even with dumb time sampling.

**Method:**
1. Decode GIF. Background = median of the four corner 3×3 patches, per frame then median across frames.
2. Alpha = 0 where RGB within Euclidean 24 of background.
3. Centroid of alpha>0; translate so centroid sits on tile center. Shared tile size = max bbox + 4px pad, even.
4. Build one palette of **16** colors from all opaque pixels (median-cut or k-means); remap every frame. Keep index 0 as transparent.
5. Take **8** uniform-time frames (same indices as A). Pack `4×2` PNG with real alpha.

**Control vs A:** Same frame indices; adds key, stabilize, quantize.

**Expected win:** `jitter`, `palette_size`. Risk: over-keying legs, hurting `loop_error`.

**Fingerprint:** `chroma-stabilize-quantize`
