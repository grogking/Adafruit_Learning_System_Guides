# Walk-cycle fixture

`walk_cycle_synth.gif` is generated, not hand-drawn:

```sh
python convert.py demo -o sprite_lab/fixtures/walk_cycle_synth.gif
```

Spec:

- 64×64 RGB GIF, 24 frames, looping
- flat magenta `#FF00FF` backdrop
- one character, side view, in-place walk
- feet plant on a shared ground row
- no camera move, no extra props

Use this fixture for agent-loop comparisons so scores stay comparable.
Real AI clips are for the README workflow, not for INDEX.json unless you add
a second named fixture and record its hash here.
