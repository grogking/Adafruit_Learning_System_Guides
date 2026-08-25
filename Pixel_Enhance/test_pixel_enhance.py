# SPDX-FileCopyrightText: 2026 grogking
#
# SPDX-License-Identifier: MIT

"""Tests: enhancement never changes width or height."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from PIL import Image  # noqa: E402

from pixel_enhance import (  # noqa: E402
    DEMO_SIZE,
    build_demo_bridge,
    detect_pixel_scale,
    enhance_file,
    enhance_image,
    quantize_rgb565,
    unique_colors,
)
import enhance as enhance_cli  # noqa: E402


class SizeContractTests(unittest.TestCase):
    def test_demo_bridge_is_160x100(self):
        image = build_demo_bridge()
        self.assertEqual(image.size, DEMO_SIZE)
        self.assertEqual(image.mode, "RGB")

    def test_enhance_keeps_demo_size(self):
        before = build_demo_bridge()
        after = enhance_image(before)
        self.assertEqual(after.size, before.size)
        self.assertNotEqual(list(before.getdata()), list(after.getdata()))
        self.assertGreater(unique_colors(after), unique_colors(before))

    def test_random_sizes_stay_put(self):
        for size in ((32, 32), (64, 32), (13, 7), (320, 240)):
            image = Image.new("RGB", size, (40, 50, 60))
            image.putpixel((1, 1), (200, 40, 40))
            image.putpixel((2, 3), (40, 180, 220))
            after = enhance_image(image)
            self.assertEqual(after.size, size, msg=size)

    def test_rgba_flattens_but_keeps_size(self):
        image = Image.new("RGBA", (24, 18), (10, 20, 30, 255))
        after = enhance_image(image)
        self.assertEqual(after.size, (24, 18))
        self.assertEqual(after.mode, "RGB")


class NativeGridTests(unittest.TestCase):
    def test_detects_nearest_neighbor_zoom(self):
        native = build_demo_bridge()
        zoomed = native.resize((640, 400), Image.Resampling.NEAREST)
        self.assertEqual(detect_pixel_scale(zoomed), 4)

    def test_enhance_zoom_without_changing_file_size(self):
        native = build_demo_bridge()
        zoomed = native.resize((640, 400), Image.Resampling.NEAREST)
        after = enhance_image(zoomed)
        self.assertEqual(after.size, (640, 400))

    def test_photo_is_not_collapsed(self):
        image = Image.new("RGB", (32, 32))
        pixels = [
            ((x * 13 + y * 7) % 256, (x * 3) % 256, (y * 11) % 256)
            for y in range(32)
            for x in range(32)
        ]
        image.putdata(pixels)
        self.assertEqual(detect_pixel_scale(image), 1)


class DeviceExportTests(unittest.TestCase):
    def test_rgb565_stays_same_size_and_quantizes(self):
        before = build_demo_bridge()
        after = quantize_rgb565(before)
        self.assertEqual(after.size, before.size)
        reds = {i * 255 // 31 for i in range(32)}
        greens = {i * 255 // 63 for i in range(64)}
        blues = {i * 255 // 31 for i in range(32)}
        for red, green, blue in after.getdata():
            self.assertIn(red, reds)
            self.assertIn(green, greens)
            self.assertIn(blue, blues)

    def test_palette_count(self):
        before = build_demo_bridge()
        after = enhance_image(before, palette=16)
        self.assertEqual(after.size, before.size)
        self.assertLessEqual(unique_colors(after), 16)

    def test_enhance_file_writes_same_size(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "in.png"
            dst = Path(tmp) / "out.png"
            cmp_path = Path(tmp) / "cmp.png"
            build_demo_bridge().save(src)
            report = enhance_file(src, dst, compare=str(cmp_path))
            self.assertTrue(report["size_unchanged"])
            with Image.open(dst) as out:
                self.assertEqual(out.size, DEMO_SIZE)
            with Image.open(cmp_path) as strip:
                self.assertEqual(strip.size, (DEMO_SIZE[0] * 2 + 1, DEMO_SIZE[1]))


class CliTests(unittest.TestCase):
    def test_demo_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = enhance_cli.main(["demo", "-o", tmp])
            self.assertEqual(code, 0)
            self.assertTrue((Path(tmp) / "bridge_flat.png").exists())
            self.assertTrue((Path(tmp) / "bridge_enhanced.png").exists())
            self.assertTrue((Path(tmp) / "bridge_enhanced.bmp").exists())
            with Image.open(Path(tmp) / "bridge_flat.png") as before:
                with Image.open(Path(tmp) / "bridge_enhanced.png") as after:
                    self.assertEqual(before.size, after.size)
                    self.assertEqual(before.size, DEMO_SIZE)

    def test_run_command_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "bridge.png"
            dst = Path(tmp) / "out.png"
            build_demo_bridge().save(src)
            previous = os.getcwd()
            try:
                os.chdir(HERE)
                code = enhance_cli.main([str(src), "-o", str(dst)])
            finally:
                os.chdir(previous)
            self.assertEqual(code, 0)
            self.assertTrue(dst.exists())


if __name__ == "__main__":
    unittest.main()
