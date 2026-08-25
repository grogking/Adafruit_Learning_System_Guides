# Star Trek 25th Anniversary / Judgment Rites hi-res tools

Host-side toolkit for the GOG DOS games. Not CircuitPython, not Adafruit hardware.

GOG data on Windows: `G:\star trek` (25th Anniversary `TREKCD\`, Judgment Rites `TREK2\`).

## Why this exists

The original EXEs are 320×200, 8-bit. `DATA.001` stores uncompressed size as uint16 (~64KB). You cannot drop a 2× PNG into the archive.

Two install targets:

1. **Bake-down** — hi-res PNG → original-size paletted custom BMP → `patches/`
2. **True hi-res** — ScummVM overlay `hires/scale.txt` + `NAME.BMP.png` (engine work; BAN/Enterprise must be correct at 1× first)

## Confirmed: original `patches/`

`STARTREK.EXE` at `0x36932` contains `patches/%s.%s` then `Not found`, after `open data.001`. Drop files next to `DATA.DIR` as `patches/IKIRK.BMP` (basename + extension). `TREKJR.EXE` had no `patches` string.

Original EXE wants **LZSS-wrapped** files (`uint16 size` + payload). ScummVM's `patches/` path loads **raw uncompressed** files.

## BAN dest-offset (the in-flight engine bug)

`renderBan` treated `lockScreenPixels() + offset` as a 320-byte CLUT8 stride. OpenGL surfaces may have pitch padding or 32-bit pixels, which scatters console lights even when the frame chain advances.

Patch: [scummvm-patch/APPLY.md](scummvm-patch/APPLY.md)

## CLI

```sh
cd Star_Trek_HiRes
pip install -r requirements.txt
python3 -m st_hires find-games --game-dir "G:/star trek"
python3 -m st_hires extract --game-dir "G:/star trek" --out extracted
python3 -m st_hires to-png extracted/TREKCD --out png
python3 -m st_hires from-png hires/BRIDGE.BMP.png --like extracted/TREKCD/BRIDGE.BMP --palette extracted/TREKCD/PALETTE.PAL --out raw/BRIDGE.BMP
python3 -m st_hires compress raw --out "G:/star trek/Star Trek 25th Anniversary/TREKCD/patches"
```

`from-png` accepts an integer-multiple PNG (2×/4×) and nearest-neighbor downscales to the original BMP size, then quantizes to the game palette (index 0 = transparent).

## Tests

```sh
cd Star_Trek_HiRes
PYTHONPATH=. python3 -m unittest discover -s tests -v
```
