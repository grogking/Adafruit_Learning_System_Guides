# SPDX-FileCopyrightText: 2026 grogking
#
# SPDX-License-Identifier: MIT

"""Enhance an image without changing its width or height.

    python enhance.py bridge.png -o bridge_enhanced.png
    python enhance.py bridge.png --palette 16 -o bridge.bmp
    python enhance.py bridge.png --rgb565 -o bridge_565.png
    python enhance.py demo
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pixel_enhance import (
    DEMO_SIZE,
    build_demo_bridge,
    enhance_file,
    enhance_image,
    save_image,
    side_by_side,
)

HERE = Path(__file__).resolve().parent


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(
        description="Enhance a picture on its existing pixel grid. Size does not change."
    )
    parser.add_argument(
        "source",
        help="input image, or 'demo' to write the 160x100 bridge fixtures",
    )
    parser.add_argument("-o", "--output", help="output image or demo directory")
    parser.add_argument("--compare", help="optional before|after strip (2x width)")
    parser.add_argument("--contrast", type=float, default=0.34)
    parser.add_argument("--vibrance", type=float, default=0.36)
    parser.add_argument("--sharpen", type=float, default=0.7)
    parser.add_argument("--aa", type=float, default=0.38, help="jaggy anti-alias amount")
    parser.add_argument("--dither", type=float, default=20, help="Bayer strength on flat fills")
    parser.add_argument("--glow", type=float, default=0.36)
    parser.add_argument("--palette", type=int, help="Floyd-Steinberg to N indexed colors")
    parser.add_argument("--rgb565", action="store_true", help="dither onto 16-bit TFT color")
    parser.add_argument(
        "--no-native",
        action="store_true",
        help="do not collapse integer-nearest zoom before enhancing",
    )
    args = parser.parse_args(argv)
    if args.source == "demo":
        return _cmd_demo(args)
    return _cmd_run(args)


def _opts(args):
    return {
        "contrast": args.contrast,
        "vibrance": args.vibrance,
        "sharpen": args.sharpen,
        "aa": args.aa,
        "dither": args.dither,
        "glow": args.glow,
        "detect_scale": not args.no_native,
        "rgb565": args.rgb565,
        "palette": args.palette,
    }


def _cmd_run(args):
    source = Path(args.source)
    if not source.exists():
        print("source not found:", source, file=sys.stderr)
        return 1
    dest = (
        Path(args.output)
        if args.output
        else source.with_name(source.stem + "_enhanced" + source.suffix)
    )
    report = enhance_file(source, dest, compare=args.compare, **_opts(args))
    print(json.dumps(report, indent=2))
    return 0 if report["size_unchanged"] else 1


def _cmd_demo(args):
    dest_dir = Path(args.output) if args.output else HERE / "examples"
    dest_dir.mkdir(parents=True, exist_ok=True)
    before = build_demo_bridge(DEMO_SIZE)
    after = enhance_image(before, **_opts(args))
    flat = dest_dir / "bridge_flat.png"
    enhanced = dest_dir / "bridge_enhanced.png"
    compare = dest_dir / "bridge_compare.png"
    bmp = dest_dir / "bridge_enhanced.bmp"
    save_image(before, flat)
    save_image(after, enhanced)
    save_image(side_by_side(before, after), compare)
    save_image(after, bmp, palette=16)
    report = {
        "width": before.size[0],
        "height": before.size[1],
        "size_unchanged": after.size == before.size,
        "flat": str(flat),
        "enhanced": str(enhanced),
        "compare": str(compare),
        "bmp": str(bmp),
    }
    print(json.dumps(report, indent=2))
    return 0 if report["size_unchanged"] else 1


if __name__ == "__main__":
    sys.exit(main())
