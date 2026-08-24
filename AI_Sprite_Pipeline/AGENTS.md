# Agent loop for sprite methods

Use this when a Cloud Agent (or a group of subagents) should invent a better
way to go from AI video to a CircuitPython sprite sheet. Do not busy-wait.
Disk in `sprite_lab/` is the source of truth.

## Roles

| Role | Parallel? | Job |
| --- | --- | --- |
| Proposer | no | Read `sprite_lab/experiments/INDEX.json`. Add at most 3 new method cards. |
| Implementer | yes, max 3 | One card → code in `spritesheet.py` plus a `convert.py make` flag or sample name. |
| Evaluator | no | `python convert.py lab` and/or `make` on the fixture. Automatic metrics only. |
| Keeper | this conversation | Promote or stop, commit, then sleep on a one-shot timer. |

One phase per wake. After propose/keep wait ~2 minutes; after implement/evaluate
wait longer only if another agent is still running. Unsubscribe the timer when
the loop stops.

## What a method is allowed to change

Change **one axis** per experiment:

- sampling (`even` / `loop` / `delta` / `cuts` / a new function)
- registration (`feet` vs `center` vs a new anchor)
- chroma / halo
- palette size or quantize
- prompt recipe in README (then re-pack the same fixture, or add a new fixture)

Do not change sampling and registration in the same card. Do not use a vision
model as a pass/fail oracle; the metrics in `sprite.json` are the oracle.

## On-disk layout

```
sprite_lab/
  PROTOCOL.md          # this file's short form lives in RESUME.md
  STATE.md             # current phase, round, promoted default
  RESUME.md            # paste this into a later agent
  fixtures/            # walk_cycle_synth.gif (from convert.py demo/lab)
  experiments/
    INDEX.json         # every scored run
    round-00N/<method>/sprite.bmp
```

`python convert.py lab` creates the fixture, scores `even`/`delta`/`loop`, and
refreshes `INDEX.json` plus `STATE.md`.

## Promote and stop

Promote a method to the documented default when:

- all hard gates pass
- composite is at least **0.03** better than the current default
- `loop_ssim` and `post_jitter` are not worse by more than **0.05**

Stop when any of these is true: round ≥ 6, composite gain `< 0.02` for two
rounds, composite ≥ 0.85 with no failed gates, or the proposer has no new
single-axis ideas.

Default after round 1 is whatever `convert.py lab` names as `winner`, with
`even` remaining the beginner flag in README unless loop/delta beat it on
the synthetic walk.

## Resume

1. Read `sprite_lab/RESUME.md` and `STATE.md`.
2. Do **only** the current phase.
3. Run tests: `python test_spritesheet.py`.
4. Commit, push, update the PR.
5. If the loop continues, subscribe a one-shot timer whose prompt is the
   verbatim contents of `RESUME.md`.
