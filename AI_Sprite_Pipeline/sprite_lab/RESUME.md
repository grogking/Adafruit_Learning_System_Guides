# Sprite lab resume

You are continuing the AI sprite-sheet method loop in
`AI_Sprite_Pipeline/`.

1. Read `sprite_lab/STATE.md` and `sprite_lab/experiments/INDEX.json`.
2. Honor AGENTS.md. One phase only: propose, implement, evaluate, or keep.
3. Fixture: `python convert.py demo` or `python convert.py lab`.
4. Metrics come from `sprite.json` / INDEX.json. Do not eyeball screenshots
   as the pass/fail signal.
5. After you change `spritesheet.py`, run `python test_spritesheet.py`.
6. Commit, push, and stop if STATE.md says the loop is done; otherwise leave
   STATE.md pointing at the next phase.

Do not add CLI flags unless the method cannot be expressed as a `--sample`
or `--anchor` value. Do not introduce TexturePacker-style atlases.
