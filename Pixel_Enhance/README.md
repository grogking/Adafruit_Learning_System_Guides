# Pixel Enhance (same resolution)

Host-side tool that makes a low-res picture look better **without adding
pixels**. Upscalers (hqx, xBR, AI super-res) invent a larger grid. This path
keeps the original width and height and spends those pixels more carefully.

That is the right move for CircuitPython displays: a PyGamer is 160×128, a
Matrix Portal is 64×32, a PyPortal is 320×240. Making the bitmap bigger does
not make the panel bigger.

## What it does

1. **Native grid.** If the file is integer-nearest zoomed pixel art (a 40×24
   drawing saved at 160×96), work happens on 40×24 and the file is written
   back at the original size.
2. **Punch.** S-curve contrast, vibrance, unsharp mask.
3. **Jaggy AA.** Staircase corners get a mid-color; flat fills stay flat.
4. **Flat dither.** Ordered Bayer only where a 3×3 neighborhood is already
   even, so walls gain a gradient and LCARS buttons stay solid.
5. **Glow.** 1px bloom on lamps and screens.
6. **Device color (optional).** Floyd-Steinberg onto RGB565 or an indexed BMP.

The file you write is the same size as the file you opened.

## Usage

```sh
cd Pixel_Enhance
pip install -r requirements.txt   # Pillow

python enhance.py your.png -o your_enhanced.png
python enhance.py your.png --compare before_after.png
python enhance.py your.png --palette 16 -o your.bmp
python enhance.py your.png --rgb565 -o your_565.png
python enhance.py demo
```

`demo` writes the 160×100 command-bridge fixture:

| file | what |
| --- | --- |
| `examples/bridge_flat.png` | posterized, jaggy "before" |
| `examples/bridge_enhanced.png` | same 160×100 after the pass |
| `examples/bridge_compare.png` | before \| after (preview only; 2× width) |
| `examples/bridge_enhanced.bmp` | 16-color BMP for `displayio` |
| `examples/bridge_scene.png` | the same bridge scene locked to 192×128 |
| `examples/bridge_scene_enhanced.png` | that 192×128 file after the same pass |

On device, copy `bridge_enhanced.bmp` plus `code.py` to CIRCUITPY.
`Group(scale=2)` on a 320×240 panel still uses the 160×100 source.

## Flags

| Flag | Default | Notes |
| --- | --- | --- |
| `--contrast` | `0.34` | value-channel S-curve |
| `--vibrance` | `0.36` | mid-saturation boost |
| `--sharpen` | `0.7` | unsharp mask |
| `--aa` | `0.38` | jaggy blend amount |
| `--dither` | `20` | Bayer strength on metal/walls (0 disables) |
| `--glow` | `0.36` | highlight bloom (0 disables) |
| `--palette N` | off | Floyd-Steinberg to N colors |
| `--rgb565` | off | 16-bit TFT / RGB-matrix color |
| `--no-native` | off | skip integer-zoom collapse |
| `--compare` | off | write a before\|after strip |

Do not pass a target width. There is no scaler.

## Tests

```sh
python test_pixel_enhance.py
```
