# SPDX-FileCopyrightText: 2026 grogking
#
# SPDX-License-Identifier: MIT

"""Play an indexed BMP sprite sheet on a CircuitPython display.

Copy sprite.bmp and this file to CIRCUITPY. You also need the
adafruit_imageload library in /lib.

The host tool writes a horizontal strip: frame i is TileGrid index i.
palette.make_transparent(0) matches convert.py, which always stores the
chroma key at palette index 0.
"""

import time
import board
import displayio
import adafruit_imageload

TILE = 32
FRAME_TIME = 0.1
SPRITE_FILE = "sprite.bmp"

display = board.DISPLAY

bitmap, palette = adafruit_imageload.load(
    SPRITE_FILE,
    bitmap=displayio.Bitmap,
    palette=displayio.Palette,
)
palette.make_transparent(0)

sprite = displayio.TileGrid(
    bitmap,
    pixel_shader=palette,
    width=1,
    height=1,
    tile_width=TILE,
    tile_height=TILE,
    default_tile=0,
)

group = displayio.Group(scale=2)
group.append(sprite)
try:
    display.root_group = group
except AttributeError:
    display.show(group)

frame_count = bitmap.width // TILE
frame = 0
while True:
    sprite[0] = frame
    frame = (frame + 1) % frame_count
    time.sleep(FRAME_TIME)
