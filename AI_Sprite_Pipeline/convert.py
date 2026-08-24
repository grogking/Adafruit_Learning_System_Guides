# SPDX-FileCopyrightText: 2026 grogking
#
# SPDX-License-Identifier: MIT

"""Turn a short AI clip into a CircuitPython indexed BMP sprite sheet.

    python convert.py demo
    python convert.py make walk.gif -o sprite.bmp
    python convert.py info sprite.bmp
    python convert.py preview sprite.bmp
    python convert.py lab
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from spritesheet import (
    DEFAULT_FRAMES,
    DEFAULT_PALETTE,
    DEFAULT_TILE,
    SpriteError,
    bmp_to_preview,
    build_demo_gif,
    info_report,
    make_spritesheet,
)

HERE = Path(__file__).resolve().parent
LAB = HERE / "sprite_lab"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Pack a locked-camera clip into a CircuitPython sprite sheet."
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    make = sub.add_parser("make", help="clip/gif/folder/grid -> indexed BMP")
    make.add_argument("source", help="video, gif, image, or folder of frames")
    make.add_argument("-o", "--output", help="output .bmp path")
    make.add_argument("--tile", type=int, default=DEFAULT_TILE, choices=(8, 16, 32))
    make.add_argument("--frames", type=int, default=DEFAULT_FRAMES)
    make.add_argument("--palette", type=int, default=DEFAULT_PALETTE, choices=(8, 16))
    make.add_argument("--chroma", default="auto", help="auto, magenta, green, or #RRGGBB")
    make.add_argument("--sample", default="even", choices=("even", "loop", "delta", "cuts"))
    make.add_argument("--anchor", default="feet", choices=("feet", "center"))
    make.add_argument("--grid", help="slice a contact sheet, e.g. 8x1 or 1x8")
    make.add_argument("--anim", choices=("bob",), help="fake idle motion from a still")
    make.add_argument("--no-preview", action="store_true")

    info = sub.add_parser("info", help="print BMP tile / palette facts")
    info.add_argument("bitmap")
    info.add_argument("--tile", type=int, default=None)

    preview = sub.add_parser("preview", help="slice a BMP into a looping GIF")
    preview.add_argument("bitmap")
    preview.add_argument("--tile", type=int, default=DEFAULT_TILE)
    preview.add_argument("-o", "--output")

    demo = sub.add_parser("demo", help="write a synthetic magenta walk-cycle GIF")
    demo.add_argument("-o", "--output", default=str(HERE / "examples" / "walk_cycle_synth.gif"))

    lab = sub.add_parser("lab", help="score even/delta/loop sampling on the demo GIF")
    lab.add_argument("-o", "--output", default=str(LAB / "experiments"))

    args = parser.parse_args(argv)
    try:
        if args.cmd == "make":
            return _cmd_make(args)
        if args.cmd == "info":
            return _cmd_info(args)
        if args.cmd == "preview":
            return _cmd_preview(args)
        if args.cmd == "demo":
            return _cmd_demo(args)
        if args.cmd == "lab":
            return _cmd_lab(args)
    except SpriteError as err:
        print("error: %s" % err, file=sys.stderr)
        return 2
    parser.error("unknown command")
    return 2


def _cmd_make(args):
    source = Path(args.source)
    output = Path(args.output) if args.output else source.with_suffix(".bmp")
    report = make_spritesheet(
        source,
        output,
        tile=args.tile,
        frames=args.frames,
        palette_size=args.palette,
        chroma=args.chroma,
        sample=args.sample,
        anchor=args.anchor,
        grid=args.grid,
        anim=args.anim,
        preview=not args.no_preview,
    )
    _print_report(report)
    return 0 if report.get("pass") else 1


def _cmd_info(args):
    report = info_report(args.bitmap, tile=args.tile)
    print(json.dumps(report, indent=2))
    return 0 if report.get("divisible") and report.get("bmp3") else 1


def _cmd_preview(args):
    out = bmp_to_preview(args.bitmap, args.tile, out_gif=args.output)
    print("wrote %s" % out)
    return 0


def _cmd_demo(args):
    path = build_demo_gif(args.output)
    print("wrote %s" % path)
    return 0


def _cmd_lab(args):
    fixture = LAB / "fixtures" / "walk_cycle_synth.gif"
    build_demo_gif(fixture)
    out_root = Path(args.output) / "round-001"
    methods = ("even", "delta", "loop")
    records = []
    for method in methods:
        dest = out_root / method / "sprite.bmp"
        report = make_spritesheet(
            fixture,
            dest,
            tile=32,
            frames=8,
            sample=method,
            chroma="magenta",
            anchor="feet",
        )
        record = {
            "id": "R001-%s" % method,
            "method": method,
            "output": _relpath(dest),
            "pass": report["pass"],
            "composite": report["composite"],
            "scores": report["scores"],
            "gates": report["gates"],
            "hints": report["hints"],
        }
        records.append(record)
        print("%s  composite=%s  pass=%s  loop=%s  jitter=%s" % (
            method,
            report["composite"],
            report["pass"],
            report["scores"]["loop_ssim"],
            report["scores"]["post_jitter"],
        ))

    ranked = sorted(records, key=lambda item: (item["pass"], item["composite"]), reverse=True)
    winner = ranked[0]
    even = next(item for item in records if item["method"] == "even")
    # Keep the beginner default unless another sampler clearly wins.
    if (
        winner["method"] != "even"
        and winner["pass"]
        and winner["composite"] >= even["composite"] + 0.03
    ):
        promoted = winner["method"]
    else:
        promoted = "even"
    index = {
        "round": 1,
        "fixture": _relpath(fixture),
        "winner": winner["method"],
        "promoted_default": promoted,
        "experiments": records,
    }
    index_path = Path(args.output) / "INDEX.json"
    index_path.parent.mkdir(parents=True, exist_ok=True)
    index_path.write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
    _write_lab_state(winner, promoted, records)
    print("winner: %s (documented default: %s)" % (winner["method"], promoted))
    print("wrote %s" % index_path)
    return 0


def _write_lab_state(winner, promoted, records):
    LAB.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Sprite lab state",
        "",
        "phase: keep",
        "round: 1",
        "default_sample: %s" % promoted,
        "",
        "## Round 1",
        "",
    ]
    for record in records:
        lines.append(
            "- `%s`: composite=%s pass=%s loop=%s post_jitter=%s"
            % (
                record["method"],
                record["composite"],
                record["pass"],
                record["scores"]["loop_ssim"],
                record["scores"]["post_jitter"],
            )
        )
    lines.append("")
    lines.append(
        "Best score this round: `%s`. Documented default: `%s` "
        "(promote only if composite is >= even + 0.03). Re-run "
        "`python convert.py lab` after changing extract/register code."
        % (winner["method"], promoted)
    )
    lines.append("")
    (LAB / "STATE.md").write_text("\n".join(lines), encoding="utf-8")


def _relpath(path):
    path = Path(path)
    try:
        return str(path.resolve().relative_to(HERE))
    except ValueError:
        return str(path)


def _print_report(report):
    print("wrote %s" % report["output"])
    if report.get("preview"):
        print("preview %s" % report["preview"])
    print("tile=%s frames=%s colors=%s chroma=%s sample=%s" % (
        report["tile"],
        report["frames"],
        report["palette_size"],
        report["chroma"],
        report["sample"],
    ))
    print("pass=%s composite=%s" % (report["pass"], report["composite"]))
    scores = report["scores"]
    print(
        "loop=%s adj=%s jitter=%s occupancy=%s"
        % (scores["loop_ssim"], scores["adj_ssim"], scores["post_jitter"], scores["occupancy"])
    )
    for hint in report.get("hints") or []:
        print("hint: %s" % hint)
    failed = [name for name, ok in report["gates"].items() if not ok]
    if failed:
        print("failed gates: %s" % ", ".join(failed))


if __name__ == "__main__":
    sys.exit(main())
