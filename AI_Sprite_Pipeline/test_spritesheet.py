# SPDX-FileCopyrightText: 2026 grogking
#
# SPDX-License-Identifier: MIT

"""Tests for the host-side CircuitPython sprite sheet packer."""

from __future__ import annotations

import json
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from PIL import Image  # noqa: E402

from spritesheet import (  # noqa: E402
    MAGENTA,
    build_demo_gif,
    info_report,
    make_spritesheet,
    read_bmp3,
    slice_grid,
)


class DemoGifTests(unittest.TestCase):
    def test_demo_gif_loops(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "walk.gif"
            build_demo_gif(path, size=64, nframes=24)
            self.assertTrue(path.exists())
            with Image.open(path) as image:
                self.assertEqual(image.size, (64, 64))
                self.assertGreaterEqual(getattr(image, "n_frames", 1), 12)


class PackerTests(unittest.TestCase):
    def test_make_even_sheet_is_bmp3_indexed(self):
        with tempfile.TemporaryDirectory() as tmp:
            gif = Path(tmp) / "walk.gif"
            bmp = Path(tmp) / "sprite.bmp"
            build_demo_gif(gif)
            report = make_spritesheet(gif, bmp, tile=32, frames=8, sample="even")
            self.assertTrue(bmp.exists())
            info = read_bmp3(bmp)
            self.assertEqual(info["bi_size"], 40)
            self.assertEqual(info["compression"], 0)
            self.assertEqual(info["width"], 32 * 8)
            self.assertEqual(info["height"], 32)
            self.assertEqual(info["bits"], 4)
            self.assertEqual(info["palette"][0], MAGENTA)
            self.assertTrue(report["pass"])
            self.assertEqual(report["frames"], 8)
            self.assertGreater(report["scores"]["occupancy"], 0.05)
            data = bmp.read_bytes()
            self.assertEqual(data[:2], b"BM")
            off = struct.unpack_from("<I", data, 10)[0]
            self.assertEqual(off, 14 + 40 + len(info["palette"]) * 4)

    def test_chroma_index_zero_not_used_by_character(self):
        with tempfile.TemporaryDirectory() as tmp:
            gif = Path(tmp) / "walk.gif"
            bmp = Path(tmp) / "sprite.bmp"
            build_demo_gif(gif)
            make_spritesheet(gif, bmp, tile=32, frames=8)
            info = read_bmp3(bmp)
            # Transparent padding uses 0; some interior pixel must be nonzero.
            self.assertIn(0, info["indices"])
            self.assertTrue(any(index for index in info["indices"]))

    def test_bob_from_still(self):
        with tempfile.TemporaryDirectory() as tmp:
            still = Path(tmp) / "hero.png"
            image = Image.new("RGB", (48, 48), MAGENTA)
            for x in range(16, 32):
                for y in range(10, 40):
                    image.putpixel((x, y), (20, 80, 200))
            image.save(still)
            bmp = Path(tmp) / "bob.bmp"
            report = make_spritesheet(still, bmp, tile=32, frames=4, anim="bob")
            self.assertEqual(report["frames"], 4)
            info = read_bmp3(bmp)
            self.assertEqual(info["width"], 128)

    def test_grid_slice(self):
        sheet = Image.new("RGBA", (64, 16), (255, 0, 255, 255))
        for col, color in enumerate(((255, 0, 0, 255), (0, 255, 0, 255), (0, 0, 255, 255), (255, 255, 0, 255))):
            for x in range(16):
                for y in range(16):
                    sheet.putpixel((col * 16 + x, y), color)
        frames = slice_grid(sheet, "4x1")
        self.assertEqual(len(frames), 4)
        self.assertEqual(frames[2].getpixel((8, 8))[:3], (0, 0, 255))

    def test_info_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            gif = Path(tmp) / "walk.gif"
            bmp = Path(tmp) / "sprite.bmp"
            build_demo_gif(gif)
            make_spritesheet(gif, bmp, tile=16, frames=4)
            report = info_report(bmp)
            self.assertEqual(report["tile"], 16)
            self.assertEqual(report["frames"], 4)
            self.assertTrue(report["divisible"])
            self.assertTrue(report["bmp3"])


class LabCommandTests(unittest.TestCase):
    def test_lab_writes_index(self):
        import convert

        previous = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(HERE)
            convert.LAB = Path(tmp) / "sprite_lab"
            dest = Path(tmp) / "experiments"
            try:
                code = convert.main(["lab", "-o", str(dest)])
            finally:
                os.chdir(previous)
            self.assertEqual(code, 0)
            index = json.loads((dest / "INDEX.json").read_text(encoding="utf-8"))
            self.assertEqual(len(index["experiments"]), 3)
            self.assertIn(index["winner"], ("even", "delta", "loop"))
            self.assertEqual(index["promoted_default"], "even")
            self.assertTrue((convert.LAB / "STATE.md").exists())


if __name__ == "__main__":
    unittest.main()
