# AI Sprite Pipeline

A small host-side tool that turns a **short locked-camera clip** into a
CircuitPython `displayio.TileGrid` sprite sheet. Existing AI sprite products
are hard because they expose crop UIs, atlas formats, and a dozen export
targets. This path is three steps:

1. Generate (or record) a 2–4 second clip of **one character**, **in place**,
   on a **flat magenta** background, **static camera**.
2. Pack it: `python convert.py make walk.mp4 -o sprite.bmp`
3. Copy `sprite.bmp` plus `code.py` to `CIRCUITPY` and let `TileGrid` animate
   by index.

Video is the right source. Independent stills drift in scale, crop, and outfit.
A video model already keeps identity across time; this tool only **samples
keyframes**, **mattes**, **nails the feet**, and **writes an indexed BMP**.

## Why the other tools feel hard

| Step they ask for | What actually matters on a PyGamer |
| --- | --- |
| TexturePacker / JSON atlas | `TileGrid` needs a regular grid, no trim/rotate |
| Per-frame background removal | A chroma key on a flat backdrop is enough |
| Per-frame crop-to-fit | That is what makes the character bounce |
| 256-color dithered PNG | SAMD51 RAM wants 16 colors, nearest-neighbor |
| Engine-specific sheets | One BMP3 indexed file, chroma at **index 0** |

If the GIF preview still bounces, regenerate the clip (locked camera, in-place
walk). Do not add more packer knobs.

## Default workflow

Prompt any image-to-video model (Kling, Seedance, Runway, Hailuo, …) from a
single still when you can:

> side view in-place walk cycle, looping, feet on an invisible ground line,
> full body visible, flat #FF00FF background, static camera, no zoom, no pan,
> even lighting, no shadow, no blur

Keep it to about **3 seconds** and **one cycle**. Then:

```sh
cd AI_Sprite_Pipeline
pip install -r requirements.txt   # Pillow
# ffmpeg is required only for mp4/webm/mov

python convert.py make walk.mp4 -o sprite.bmp
python convert.py info sprite.bmp
python convert.py preview sprite.bmp
```

`make` writes:

- `sprite.bmp` — BMP3 indexed, horizontal strip, magenta at palette index 0
- `sprite.gif` — looping preview
- `sprite.json` — tile size, scores, and hints

Playback on device is always:

```python
palette.make_transparent(0)
sprite = displayio.TileGrid(..., tile_width=32, tile_height=32)
sprite[0] = frame
```

No atlas JSON is needed.

### Try it without an AI clip

```sh
python convert.py demo -o examples/walk_cycle_synth.gif
python convert.py make examples/walk_cycle_synth.gif -o sprite.bmp
```

## Commands

```
python convert.py make INPUT [-o OUT.bmp]
python convert.py info  FILE.bmp
python convert.py preview FILE.bmp
python convert.py demo
python convert.py lab
```

Optional flags on `make` (everything else is a default, not a setting):

| Flag | Default | Notes |
| --- | --- | --- |
| `--tile` | `32` | `8`, `16`, or `32` |
| `--frames` | `8` | `2`–`16`. Do not duplicate frame 0 at the end |
| `--palette` | `16` | `8` or `16` including chroma |
| `--chroma` | `auto` | `auto`, `magenta`, `green`, or `#RRGGBB` |
| `--sample` | `even` | `even`, `loop`, `delta`, `cuts` |
| `--anchor` | `feet` | `feet` (walk/idle) or `center` (orbs) |
| `--grid` | unset | Slice a contact sheet, e.g. `8x1` |
| `--anim bob` | unset | Fake idle from a single still |
| `--no-preview` | off | Skip the GIF |

`INPUT` may be `.mp4/.webm/.mov/.gif/.webp`, a still, a grid PNG, or a folder
of frames.

## What the packer does

1. Drop the first/last 10% of the clip (AI ease-in and identity melt).
2. Take **8 even keyframes**. `--sample loop` searches for a return-to-start
   pose; `--sample cuts` is only for attacks.
3. Chroma-key the backdrop and punch halo pixels.
4. **Feet-lock**: one global scale, one global ground line, hip-x of the
   bottom 40% of the mask. Never scale each frame to fill the tile.
5. Quantize all frames together. **Index 0 is always chroma.** No dither.
6. Pack a horizontal strip. Reject sheets that will not fit `TileGrid` or
   that decode above ~24 KB.

Magenta is the default key. Green shows up in clothes; white and black show up
in eyes and outlines.

## Device notes

- PyGamer / PyBadge: 32×32 × 8 frames × 16 colors is about 4 KB of bitmap RAM.
  `Group(scale=2)` on 160×128 is a good on-screen size.
- HalloWing M4 / CLUE: same sheet, maybe `scale=3`.
- MatrixPortal: prefer a vertical 64×32 strip and `OnDiskBitmap`; this tool
  emits the handheld horizontal strip.
- Copy `adafruit_imageload` into `/lib`. CircuitPython 9 uses
  `display.root_group = group`.

## Looping agents on this problem

The conversion math is small. The design space is not: sampling, registration,
and prompting all change the GIF. Agents should **not** debate in chat. They
should add a method, run metrics, and keep or discard it.

```sh
python convert.py lab
```

That rebuilds the synthetic walk GIF, packs it with `even`, `delta`, and
`loop` sampling, and writes `sprite_lab/experiments/INDEX.json`. Read
[AGENTS.md](AGENTS.md) for the propose → implement → evaluate → keep loop,
including how a later Cloud Agent resumes from `sprite_lab/RESUME.md`.

Quality numbers the loop already scores:

- `loop_ssim` — first vs last frame (walk/idle should come home)
- `post_jitter` — feet after alignment (should be ~0)
- `adj_ssim` — too high means duplicate frames; too low means morphing
- `occupancy` — character fills a sensible fraction of the tile
- gates — BMP3, index-0 chroma, divisible tiles, RAM budget

If `pre_jitter` is high, regenerate the **video**. Do not add a stabilizer
slider.

## Tests

```sh
python test_spritesheet.py
```
