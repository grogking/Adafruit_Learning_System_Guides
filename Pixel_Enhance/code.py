# SPDX-FileCopyrightText: 2026 grogking
#
# SPDX-License-Identifier: MIT

"""Show an enhanced same-size BMP on a board with board.DISPLAY.

Copy bridge_enhanced.bmp plus this file to CIRCUITPY. The bitmap is 160x100;
Group(scale=2) fills a 320x240 PyPortal without inventing extra source pixels.
"""

import board
import displayio
import adafruit_imageload

display = board.DISPLAY
bitmap, palette = adafruit_imageload.load(
    "bridge_enhanced.bmp",
    bitmap=displayio.Bitmap,
    palette=displayio.Palette,
)

tile = displayio.TileGrid(bitmap, pixel_shader=palette)
group = displayio.Group(scale=2)
group.append(tile)
display.root_group = group

while True:
    pass
