# Proposer rules (read every propose phase)

- Emit at most 3 cards. Each needs a new method name not already in INDEX.json.
- Prefer a **single-axis** change vs the current default (sampling XOR
  registration XOR chroma XOR palette).
- Ban: “ask a VLM to pick frames”, manual Photoshop, non-reproducible seeds.
- If nothing orthogonal remains, write `queue.json` with
  `"no_new_methods": true` so the keeper can stop.
- Implement the idea as a `--sample` / `--anchor` value or a small function
  in `spritesheet.py`. Then `python convert.py lab` (or `make` on a new
  named fixture) is the evaluator.
