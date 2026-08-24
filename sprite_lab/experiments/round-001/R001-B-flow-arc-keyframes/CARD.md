# R001-B — Flow-arc keyframes

**Hypothesis:** AI video (and even GIFs with easing) bunches frames at turnarounds. Sampling at equal *cumulative motion* yields a more unique, evenly posed walk than equal time.

**Method:**
1. Decode GIF → grayscale frames.
2. Motion energy `e[t] = mean(|frame[t]-frame[t-1]|)`; `e[0]=0`. CDF = cumsum.
3. Pick **8** frames at equal CDF quantiles (include first; wrap last toward loop by treating `e_wrap = mean(|frame[0]-frame[-1]|)` as extra).
4. Same bbox-to-shared-tile pack as R001-A (`4×2` PNG). No quantize.

**Control vs A:** Identical packing; only the index picker changes.

**Expected win:** Higher `frame_uniqueness` if the GIF has any easing. On a perfectly uniform synth, scores should ≈ A (that's a useful negative result).

**Fingerprint:** `flow-arc-keyframes`
