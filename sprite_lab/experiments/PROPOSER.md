# Proposer rules (read every propose phase)

- Emit ≤3 cards. Each needs a new `fingerprint` string not in `INDEX.tried_fingerprints`.
- Prefer a **single-axis** change vs the current winner (sampling XOR cleanup XOR packing).
- Ban: “ask a VLM to pick frames”, manual Photoshop, non-reproducible seeds with no recorded seed.
- If nothing orthogonal remains, set `experiments/queue.json` to `{"round": N, "no_new_methods": true, "cards": []}` so Keeper can stop.
- Card path: `experiments/round-NNN/<id>-<slug>/CARD.md` with Hypothesis / Method / Control / Fingerprint headings like round 1.
