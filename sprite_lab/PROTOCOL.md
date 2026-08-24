# Sprite Sheet Agent Loop

Invent, implement, and score methods that turn AI video/GIF/image sequences into looping 2D sprite sheets. One keeper conversation; specialist subagents; **no busy-wait**. Disk is the source of truth.

## Roles

| Role | Who | Writes | Never does |
|---|---|---|---|
| **Keeper** | This Cloud Agent conversation | `STATE.md`, `LOCK.json`, promotion, timer | Invent methods or tune pixels |
| **Proposer** | Subagent | New cards in `experiments/queue.json` + `round-NNN/<id>/CARD.md` | Implement or score |
| **Implementer** | 1 subagent per card (parallel, max 3) | `method.md` or `method.py`, `output/` | Change queue order or scores |
| **Evaluator** | 1 subagent per round | `output/scores.json`, updates `INDEX.json` | Propose new methods |

Keeper sequence per wake (strict):

1. Read `STATE.md` → `experiments/INDEX.json` → `experiments/queue.json` → `LOCK.json`.
2. If `status: stopped`, unsubscribe timer `sprite-lab-loop`, halt.
3. If lock held by another live run (`expires_at` in the future), exit.
4. Take lock. Run **exactly one phase** below. Commit + push. Release lock or refresh it.
5. Subscribe a **once** timer (never poll/sleep). End the turn.

Phases (one per wake):

| `STATE.phase` | Action | Next phase |
|---|---|---|
| `propose` | Spawn Proposer. It may add ≤3 cards that are not near-duplicates of `INDEX`. | `implement` |
| `implement` | Spawn ≤3 Implementers in parallel, one per `status: queued` card. | `evaluate` |
| `evaluate` | Spawn Evaluator on all `status: implemented` cards this round. | `keep` |
| `keep` | Rank, maybe promote, maybe stop. If continuing: bump round, set `propose`. | `propose` or `stopped` |

## Cloud Agent mechanics

- **Parallelism:** Implementers only. Proposer and Evaluator are serial.
- **No busy-wait:** After spawning work that might outlive this turn, or after finishing a phase, `subscribe_timer` with `once: true`. Do not `sleep` loops. Do not re-subscribe a live timer with the same `name` without unsubscribing first.
- **Timer name:** `sprite-lab-loop`
- **Timer delay:** 120s after propose/keep (cheap); 600s after implement/evaluate (work).
- **Timer prompt:** verbatim contents of `RESUME.md`.
- **Git:** branch `cursor/sprite-sheet-agent-loop-96be` (or successor). Commit after every phase. Push before sleeping.
- **Subagent prompt must include:** absolute path `/workspace/sprite_lab`, the experiment `id`, and “read CARD.md; write only under that experiment dir.”

## Method contract (every Implementer)

CLI or documented command that reads one input sequence and writes:

```
experiments/round-NNN/<id>/output/
  spritesheet.png      # packed grid, transparent or magenta-key OK
  frames/frame_XXX.png # extracted cells, same size
  meta.json            # {frame_count, tile_w, tile_h, cols, rows, fps, palette_colors}
```

Input for round 1: `fixtures/walk_cycle_synth.gif` (generate if missing; see `fixtures/README.md`).

## Metrics (Evaluator, automatic only)

All scores in `[0,1]`, **higher is better**. Computed vs the produced sheet/frames, plus cyclic walk assumptions. Gold overlay is optional (`fixtures/walk_cycle_gold/`).

| Key | How | Fail if |
|---|---|---|
| `loop_error` | `1 - mean_abs_diff(frame[0], frame[-1])` after centroid-align; plus wrap-diff of consecutive last→first vs median consecutive diff | `< 0.70` |
| `jitter` | `1 - clamp(std(centroid_xy) / tile_w, 0, 1)` over frames | `< 0.60` |
| `palette_size` | `1.0` if unique RGB ≤ 16; else `max(0, 1 - (n-16)/240)` | n/a (soft) |
| `frame_uniqueness` | unique frames / count using aHash Hamming > 6 as distinct; then `1 - abs(ratio - 0.85)` so both dupes and over-cut hurt | `< 0.40` |
| `frame_count_ok` | 1 if count in `[6, 16]`, else 0 | `== 0` |

```
composite = 0.35*loop_error + 0.25*jitter + 0.15*palette_size
          + 0.25*frame_uniqueness
hard_fail = frame_count_ok==0 or loop_error<0.70 or jitter<0.60
```

Write `output/scores.json` with raw extras: `n_frames`, `n_colors`, `centroid_std_px`, `ahash_dupes`.

## Stopping (Keeper, phase `keep`)

Stop when **any** is true:

1. `round >= max_rounds` (default **6**).
2. Plateau: best `composite` improved by **< 0.02** for **2** consecutive rounds.
3. Win: `composite >= 0.85` and not `hard_fail`.
4. Empty propose: Proposer wrote `"no_new_methods": true`.
5. `budget_wakes` exhausted (default **20**).

## Promotion

A scored method becomes `pipeline/default.yaml` when **all** hold:

- not `hard_fail`
- `composite` ≥ current default + **0.03** (or default is `none`)
- `loop_error` and `jitter` not worse than default by **> 0.05**
- Evaluator ran on the **same fixture hash** as `fixtures/MANIFEST.json`

Promotion steps: copy method path + scores into `pipeline/default.yaml` and `pipeline/CHANGELOG.md`; set `STATE.winner`; git tag message `sprite-lab: promote <id>`. Candidates that beat default on composite but fail a gate go to `pipeline/candidates/`.

## Resume

Any human or agent: open this repo on the loop branch, read `RESUME.md`, continue. Details in `RESUME.md`.
