# SPDX-FileCopyrightText: 2026 grogking
#
# SPDX-License-Identifier: MIT

"""Host-side helpers that turn a short clip into a CircuitPython sprite sheet.

The default path is: locked-camera video or GIF -> even keyframes -> chroma
matte -> feet-lock register -> shared 16-color palette -> indexed BMP3.
"""

from __future__ import annotations

import json
import math
import os
import shutil
import struct
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

from PIL import Image, ImageDraw, ImageSequence

MAGENTA = (255, 0, 255)
GREEN = (0, 255, 0)
CHROMA_THRESHOLD = 24
HEAD_TAIL_TRIM = 0.10
WORKING_SCALE = 4
OPAQUE_ALPHA = 16
SPECK_MIN = 2
TILE_MARGIN = 2
DEFAULT_TILE = 32
DEFAULT_FRAMES = 8
DEFAULT_PALETTE = 16
MIN_FRAMES = 2
MAX_FRAMES = 16
MAX_BITMAP_BYTES = 24576
MAX_PIXELS = 16384

VIDEO_SUFFIXES = {".mp4", ".webm", ".mov", ".mkv", ".avi", ".m4v"}
STILL_SUFFIXES = {".png", ".bmp", ".jpg", ".jpeg"}
ANIM_SUFFIXES = {".gif", ".webp"}


class SpriteError(ValueError):
    """User-facing conversion error."""


def make_spritesheet(
    source,
    out_bmp,
    tile=DEFAULT_TILE,
    frames=DEFAULT_FRAMES,
    palette_size=DEFAULT_PALETTE,
    chroma="auto",
    sample="even",
    anchor="feet",
    grid=None,
    anim=None,
    preview=True,
    write_json=True,
):
    """Build an indexed BMP sprite sheet from video, GIF, image, or a folder."""
    tile = int(tile)
    frames = int(frames)
    palette_size = int(palette_size)
    if tile not in (8, 16, 32):
        raise SpriteError("tile must be 8, 16, or 32")
    if not MIN_FRAMES <= frames <= MAX_FRAMES:
        raise SpriteError("frames must be between 2 and 16")
    if palette_size not in (8, 16):
        raise SpriteError("palette must be 8 or 16")
    if sample not in ("even", "loop", "delta", "cuts"):
        raise SpriteError("sample must be even, loop, delta, or cuts")
    if anchor not in ("feet", "center"):
        raise SpriteError("anchor must be feet or center")

    source_path = Path(source)
    loaded = load_source(source_path, grid=grid, anim=anim)
    sampled, sample_meta = sample_frames(loaded, frames, method=sample)

    chroma_rgb = resolve_chroma(chroma, sampled[0])
    matted = [matte_frame(frame, chroma_rgb) for frame in sampled]
    analyses = [analyze_mask(frame) for frame in matted]
    if not any(analyses):
        raise SpriteError("chroma key removed every pixel; try --chroma magenta or green")

    aligned, align_meta = align_frames(matted, analyses, tile=tile, anchor=anchor)
    indices, palette = quantize_frames(aligned, palette_size, chroma_rgb)
    width = tile * len(aligned)
    height = tile
    pixels = []
    for row in range(height):
        for frame_i, _frame in enumerate(aligned):
            start = row * tile
            pixels.extend(indices[frame_i][start : start + tile])

    out_path = Path(out_bmp)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    write_bmp3(out_path, pixels, width, height, palette)

    preview_path = out_path.with_suffix(".gif")
    if preview:
        write_preview_gif(preview_path, aligned, chroma_rgb)
    elif preview_path.exists():
        preview_path.unlink()

    report = evaluate_sheet(
        out_path,
        aligned,
        analyses,
        align_meta,
        chroma_rgb,
        sample_meta,
        tile=tile,
        palette=palette,
    )
    report.update(
        {
            "source": str(source_path),
            "output": str(out_path),
            "preview": str(preview_path) if preview else None,
            "tile": tile,
            "frames": len(aligned),
            "palette_size": len(palette),
            "chroma": "#%02X%02X%02X" % chroma_rgb,
            "sample": sample_meta.get("method", sample),
            "anchor": anchor,
        }
    )
    if write_json:
        json_path = out_path.with_suffix(".json")
        json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        report["json"] = str(json_path)
    return report


def load_source(path, grid=None, anim=None):
    path = Path(path)
    if not path.exists():
        raise SpriteError("source not found: %s" % path)
    if path.is_dir():
        files = []
        for suffix in (".png", ".gif", ".bmp", ".jpg", ".jpeg", ".webp"):
            files.extend(sorted(path.glob("*%s" % suffix)))
        if not files:
            raise SpriteError("no images in folder: %s" % path)
        frames = [_load_rgba(item) for item in files]
    else:
        suffix = path.suffix.lower()
        if suffix in VIDEO_SUFFIXES:
            frames = load_video_frames(path)
        elif suffix in ANIM_SUFFIXES:
            frames = load_gif_frames(path)
        elif suffix in STILL_SUFFIXES:
            image = _load_rgba(path)
            if grid:
                frames = slice_grid(image, grid)
            else:
                frames = [image]
        else:
            raise SpriteError("unsupported source type: %s" % suffix)

    if anim == "bob":
        frames = bob_frames(frames[0] if len(frames) == 1 else frames[0])
    elif anim:
        raise SpriteError("anim must be bob when set")
    if not frames:
        raise SpriteError("no frames loaded from %s" % path)
    return frames


def _load_rgba(path):
    with Image.open(path) as image:
        return image.convert("RGBA")


def load_gif_frames(path):
    frames = []
    with Image.open(path) as image:
        for frame in ImageSequence.Iterator(image):
            frames.append(frame.convert("RGBA").copy())
    return frames


def load_video_frames(path):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise SpriteError("ffmpeg not found; install ffmpeg or pass a GIF/PNG folder")
    tmp = tempfile.mkdtemp(prefix="sprite-frames-")
    try:
        pattern = os.path.join(tmp, "%04d.png")
        cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(path), "-vsync", "0", pattern]
        try:
            subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except subprocess.CalledProcessError as err:
            detail = err.stderr.decode("utf-8", "replace").strip()
            raise SpriteError("ffmpeg failed: %s" % (detail or err)) from err
        files = sorted(Path(tmp).glob("*.png"))
        if not files:
            raise SpriteError("ffmpeg produced no frames from %s" % path)
        return [_load_rgba(item) for item in files]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def slice_grid(image, grid):
    text = str(grid).lower().replace(" ", "")
    if "x" not in text:
        raise SpriteError("grid must look like 8x1 or 1x8")
    cols_s, rows_s = text.split("x", 1)
    try:
        cols = int(cols_s)
        rows = int(rows_s)
    except ValueError as err:
        raise SpriteError("grid must look like 8x1 or 1x8") from err
    if cols < 1 or rows < 1:
        raise SpriteError("grid cells must be positive")
    width, height = image.size
    if width % cols or height % rows:
        raise SpriteError("image %sx%s is not divisible by grid %sx%s" % (width, height, cols, rows))
    cell_w = width // cols
    cell_h = height // rows
    frames = []
    for row in range(rows):
        for col in range(cols):
            box = (col * cell_w, row * cell_h, (col + 1) * cell_w, (row + 1) * cell_h)
            frames.append(image.crop(box))
    return frames


def bob_frames(still, offsets=(0, 1, 0, -1)):
    frames = []
    for dy in offsets:
        canvas = Image.new("RGBA", still.size, (0, 0, 0, 0))
        canvas.paste(still, (0, dy))
        frames.append(canvas)
    return frames


def sample_frames(frames, count, method="even"):
    if len(frames) <= count:
        return list(frames), {"method": method, "source_frames": len(frames), "period": None}

    start = int(round(len(frames) * HEAD_TAIL_TRIM))
    end = int(round(len(frames) * (1.0 - HEAD_TAIL_TRIM)))
    if end - start < count:
        start, end = 0, len(frames)
    window = frames[start:end]
    meta = {"method": method, "source_frames": len(frames), "window": [start, end], "period": None}

    if method == "even":
        picked = _even_indices(len(window), count)
        return [window[i] for i in picked], meta
    if method == "delta":
        picked = _delta_indices(window, count)
        return [window[i] for i in picked], meta
    if method == "cuts":
        picked = _cut_indices(window, count)
        return [window[i] for i in picked], meta
    if method == "loop":
        period = _find_loop_period(window)
        meta["period"] = period
        if period is None:
            meta["method"] = "even"
            picked = _even_indices(len(window), count)
            return [window[i] for i in picked], meta
        loop_window = window[:period]
        picked = _even_indices(len(loop_window), count)
        return [loop_window[i] for i in picked], meta
    raise SpriteError("unknown sample method %s" % method)


def _even_indices(length, count):
    if count >= length:
        return list(range(length))
    return [int(i * length / count) for i in range(count)]


def _image_data(image):
    getter = getattr(image, "get_flattened_data", None)
    if getter is not None:
        return list(getter())
    return list(image.getdata())


def _frame_gray(frame, size=32):
    return _image_data(frame.convert("L").resize((size, size), Image.Resampling.NEAREST))


def _mse(a, b):
    total = 0
    for left, right in zip(a, b):
        diff = left - right
        total += diff * diff
    return total / float(len(a) or 1)


def _delta_indices(frames, count):
    grays = [_frame_gray(frame) for frame in frames]
    deltas = [0.0]
    for index in range(1, len(grays)):
        deltas.append(math.sqrt(_mse(grays[index], grays[index - 1])))
    cumulative = []
    running = 0.0
    for value in deltas:
        running += value
        cumulative.append(running)
    total = cumulative[-1] or 1.0
    targets = [i * total / count for i in range(count)]
    picked = []
    cursor = 0
    for target in targets:
        while cursor < len(cumulative) - 1 and cumulative[cursor] < target:
            cursor += 1
        if cursor not in picked:
            picked.append(cursor)
        else:
            nxt = min(cursor + 1, len(frames) - 1)
            while nxt in picked and nxt < len(frames) - 1:
                nxt += 1
            if nxt not in picked:
                picked.append(nxt)
    while len(picked) < count:
        extra = len(picked) % len(frames)
        if extra not in picked:
            picked.append(extra)
        else:
            picked.append(min(len(frames) - 1, extra + 1))
    return sorted(picked)[:count]


def _cut_indices(frames, count):
    grays = [_frame_gray(frame) for frame in frames]
    scores = []
    for index in range(1, len(grays)):
        scores.append((_mse(grays[index], grays[index - 1]), index))
    scores.sort(reverse=True)
    picked = {0}
    for _score, index in scores:
        picked.add(index)
        if len(picked) >= count:
            break
    if len(picked) < count:
        picked.update(_even_indices(len(frames), count))
    return sorted(picked)[:count]


def _find_loop_period(frames):
    if len(frames) < 8:
        return None
    grays = [_frame_gray(frame) for frame in frames]
    first = grays[0]
    errors = [_mse(gray, first) for gray in grays]
    median = sorted(errors)[len(errors) // 2] or 1.0
    lo = int(len(frames) * 0.35)
    hi = int(len(frames) * 0.90)
    best_t = None
    best_err = None
    for index in range(lo, max(lo + 1, hi)):
        err = errors[index]
        if best_err is None or err < best_err:
            best_err = err
            best_t = index
    if best_t is None or best_err is None:
        return None
    if best_err > 0.4 * median:
        return None
    return best_t


def resolve_chroma(chroma, frame):
    if chroma in (None, "auto"):
        detected = _border_mode_color(frame)
        if _chebyshev(detected, MAGENTA) <= 40:
            return MAGENTA
        if _chebyshev(detected, GREEN) <= 40:
            return GREEN
        return detected
    if chroma == "magenta":
        return MAGENTA
    if chroma == "green":
        return GREEN
    if isinstance(chroma, str) and chroma.startswith("#") and len(chroma) == 7:
        return (int(chroma[1:3], 16), int(chroma[3:5], 16), int(chroma[5:7], 16))
    raise SpriteError("chroma must be auto, magenta, green, or #RRGGBB")


def _border_mode_color(frame, border=4):
    width, height = frame.size
    pixels = frame.load()
    samples = []
    for x in range(width):
        for y in range(min(border, height)):
            samples.append(pixels[x, y][:3])
            samples.append(pixels[x, height - 1 - y][:3])
    for y in range(height):
        for x in range(min(border, width)):
            samples.append(pixels[x, y][:3])
            samples.append(pixels[width - 1 - x, y][:3])
    if not samples:
        return MAGENTA
    return Counter(samples).most_common(1)[0][0]


def _chebyshev(left, right):
    return max(abs(left[0] - right[0]), abs(left[1] - right[1]), abs(left[2] - right[2]))


def matte_frame(frame, chroma_rgb, threshold=CHROMA_THRESHOLD):
    image = frame.convert("RGBA")
    width, height = image.size
    pixels = image.load()
    for y in range(height):
        for x in range(width):
            red, green, blue, alpha = pixels[x, y]
            if alpha <= OPAQUE_ALPHA or _chebyshev((red, green, blue), chroma_rgb) <= threshold:
                pixels[x, y] = (chroma_rgb[0], chroma_rgb[1], chroma_rgb[2], 0)
    for y in range(height):
        for x in range(width):
            red, green, blue, alpha = pixels[x, y]
            if alpha <= OPAQUE_ALPHA:
                continue
            halo = False
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                nx, ny = x + dx, y + dy
                if nx < 0 or ny < 0 or nx >= width or ny >= height:
                    continue
                if pixels[nx, ny][3] <= OPAQUE_ALPHA:
                    halo = True
                    break
            if halo and _chebyshev((red, green, blue), chroma_rgb) <= threshold + 16:
                pixels[x, y] = (chroma_rgb[0], chroma_rgb[1], chroma_rgb[2], 0)
    return image


def analyze_mask(frame):
    width, height = frame.size
    pixels = frame.load()
    row_count = [0] * height
    col_count = [0] * width
    for y in range(height):
        for x in range(width):
            if pixels[x, y][3] > OPAQUE_ALPHA:
                row_count[y] += 1
                col_count[x] += 1
    solid_rows = [y for y in range(height) if row_count[y] >= SPECK_MIN]
    solid_cols = [x for x in range(width) if col_count[x] >= SPECK_MIN]
    if not solid_rows or not solid_cols:
        return None
    minx, maxx = solid_cols[0], solid_cols[-1]
    miny, maxy = solid_rows[0], solid_rows[-1]
    y_cut = miny + 0.60 * (maxy - miny)
    sum_x = 0.0
    count = 0
    all_x = 0.0
    all_n = 0
    for y in range(miny, maxy + 1):
        for x in range(minx, maxx + 1):
            if pixels[x, y][3] <= OPAQUE_ALPHA:
                continue
            all_x += x
            all_n += 1
            if y >= y_cut:
                sum_x += x
                count += 1
    hip_x = (sum_x / count) if count else (minx + maxx) / 2.0
    center_x = (all_x / all_n) if all_n else hip_x
    return {
        "ground_y": maxy,
        "hip_x": hip_x,
        "center_x": center_x,
        "minx": minx,
        "maxx": maxx,
        "miny": miny,
        "maxy": maxy,
        "w": maxx - minx + 1,
        "h": maxy - miny + 1,
        "opaque": all_n,
    }


def align_frames(frames, analyses, tile=DEFAULT_TILE, anchor="feet"):
    valid = [item for item in analyses if item]
    if not valid:
        raise SpriteError("no opaque pixels to align")
    max_w = max(item["w"] for item in valid)
    max_h = max(item["h"] for item in valid)
    grounds = sorted(item["ground_y"] for item in valid)
    global_ground = grounds[int(0.75 * (len(grounds) - 1))]
    working = tile * WORKING_SCALE
    margin = TILE_MARGIN * WORKING_SCALE
    scale = min((working - margin) / float(max_w), (working - margin) / float(max_h))
    dest_x = working / 2.0
    dest_y = working - 1

    aligned = []
    post_anchors = []
    for frame, analysis in zip(frames, analyses):
        canvas = Image.new("RGBA", (working, working), (0, 0, 0, 0))
        if analysis is None:
            aligned.append(canvas.resize((tile, tile), Image.Resampling.NEAREST))
            post_anchors.append({"hip_x": dest_x / WORKING_SCALE, "ground_y": dest_y / WORKING_SCALE})
            continue
        src_x = analysis["hip_x"] if anchor == "feet" else analysis["center_x"]
        src_y = global_ground if anchor == "feet" else (analysis["miny"] + analysis["maxy"]) / 2.0
        new_w = max(1, int(round(frame.size[0] * scale)))
        new_h = max(1, int(round(frame.size[1] * scale)))
        scaled = frame.resize((new_w, new_h), Image.Resampling.NEAREST)
        paste_x = int(round(dest_x - src_x * scale))
        paste_y = int(round(dest_y - src_y * scale))
        canvas.paste(scaled, (paste_x, paste_y), scaled)
        small = canvas.resize((tile, tile), Image.Resampling.NEAREST)
        aligned.append(small)
        post = analyze_mask(small)
        post_anchors.append(post or {"hip_x": tile / 2.0, "ground_y": tile - 1})

    meta = {
        "scale": scale,
        "global_ground": global_ground,
        "max_w": max_w,
        "max_h": max_h,
        "working": working,
        "post_anchors": post_anchors,
    }
    return aligned, meta


def quantize_frames(frames, palette_size, chroma_rgb):
    opaque_colors = []
    for frame in frames:
        width, height = frame.size
        pixels = frame.load()
        for y in range(height):
            for x in range(width):
                red, green, blue, alpha = pixels[x, y]
                if alpha > OPAQUE_ALPHA and _chebyshev((red, green, blue), chroma_rgb) > CHROMA_THRESHOLD:
                    opaque_colors.append((red, green, blue))
    colors = _median_cut(opaque_colors, max(1, palette_size - 1))
    nudged = []
    for color in colors:
        if _chebyshev(color, chroma_rgb) <= 8:
            nudged.append(_nudge_from_chroma(color, chroma_rgb))
        else:
            nudged.append(color)
    palette = [chroma_rgb] + nudged
    cache = {}
    indexed = []
    for frame in frames:
        width, height = frame.size
        pixels = frame.load()
        indices = []
        for y in range(height):
            for x in range(width):
                red, green, blue, alpha = pixels[x, y]
                if alpha <= OPAQUE_ALPHA or _chebyshev((red, green, blue), chroma_rgb) <= CHROMA_THRESHOLD:
                    indices.append(0)
                    continue
                key = (red, green, blue)
                if key not in cache:
                    cache[key] = _nearest_index(key, palette)
                indices.append(cache[key])
        indexed.append(indices)
    return indexed, palette


def _nudge_from_chroma(color, chroma_rgb):
    red, green, blue = color
    if chroma_rgb == MAGENTA:
        return (min(255, red), green, max(0, blue - 32))
    if chroma_rgb == GREEN:
        return (red, max(0, green - 32), min(255, blue + 16))
    return (max(0, red - 16), max(0, green - 16), max(0, blue - 16))


def _median_cut(colors, n_colors):
    if not colors:
        return [(40, 40, 40)]
    unique = list(Counter(colors).keys())
    if len(unique) <= n_colors:
        return unique[:n_colors]
    buckets = [unique]
    while len(buckets) < n_colors:
        buckets.sort(key=len, reverse=True)
        bucket = buckets.pop(0)
        if len(bucket) <= 1:
            buckets.append(bucket)
            break
        ranges = [
            max(c[0] for c in bucket) - min(c[0] for c in bucket),
            max(c[1] for c in bucket) - min(c[1] for c in bucket),
            max(c[2] for c in bucket) - min(c[2] for c in bucket),
        ]
        channel = ranges.index(max(ranges))
        bucket.sort(key=lambda color: color[channel])
        mid = max(1, len(bucket) // 2)
        buckets.append(bucket[:mid])
        buckets.append(bucket[mid:])
    result = []
    for bucket in buckets[:n_colors]:
        count = len(bucket) or 1
        red = sum(c[0] for c in bucket) // count
        green = sum(c[1] for c in bucket) // count
        blue = sum(c[2] for c in bucket) // count
        result.append((red, green, blue))
    return result


def _nearest_index(color, palette):
    best_i = 1 if len(palette) > 1 else 0
    best_d = None
    for index, candidate in enumerate(palette):
        if index == 0 and len(palette) > 1:
            continue
        dist = (
            (color[0] - candidate[0]) ** 2
            + (color[1] - candidate[1]) ** 2
            + (color[2] - candidate[2]) ** 2
        )
        if best_d is None or dist < best_d:
            best_d = dist
            best_i = index
    return best_i


def write_bmp3(path, indices, width, height, palette):
    ncolors = len(palette)
    if ncolors < 1:
        raise SpriteError("palette is empty")
    if ncolors > 256:
        raise SpriteError("palette cannot exceed 256 colors")
    bits = 4 if ncolors <= 16 else 8
    if bits == 4:
        row_raw = (width + 1) // 2
    else:
        row_raw = width
    stride = (row_raw + 3) & ~3
    image_size = stride * height
    pal_size = ncolors * 4
    off_bits = 14 + 40 + pal_size
    file_size = off_bits + image_size
    with open(path, "wb") as handle:
        handle.write(b"BM")
        handle.write(struct.pack("<IHHI", file_size, 0, 0, off_bits))
        handle.write(
            struct.pack(
                "<IiiHHIIiiII",
                40,
                width,
                height,
                1,
                bits,
                0,
                image_size,
                0,
                0,
                ncolors,
                0,
            )
        )
        for red, green, blue in palette:
            handle.write(struct.pack("BBBB", blue, green, red, 0))
        for y in range(height - 1, -1, -1):
            row = indices[y * width : (y + 1) * width]
            packed = bytearray(stride)
            if bits == 4:
                for x, value in enumerate(row):
                    if x % 2 == 0:
                        packed[x // 2] = (value & 0x0F) << 4
                    else:
                        packed[x // 2] |= value & 0x0F
            else:
                for x, value in enumerate(row):
                    packed[x] = value & 0xFF
            handle.write(packed)


def read_bmp3(path):
    data = Path(path).read_bytes()
    if data[:2] != b"BM":
        raise SpriteError("not a BMP file: %s" % path)
    off_bits = struct.unpack_from("<I", data, 10)[0]
    header = struct.unpack_from("<IiiHHIIiiII", data, 14)
    bi_size, width, height, _planes, bits, compression, _size, _x, _y, clr_used, _imp = header
    if bi_size != 40:
        raise SpriteError("expected BMP3 (40-byte DIB), found biSize=%s" % bi_size)
    if compression != 0:
        raise SpriteError("expected uncompressed BMP, compression=%s" % compression)
    if bits not in (1, 4, 8):
        raise SpriteError("expected indexed BMP, bitCount=%s" % bits)
    ncolors = clr_used if clr_used else (1 << bits)
    palette = []
    cursor = 14 + bi_size
    for _index in range(ncolors):
        blue, green, red, _alpha = struct.unpack_from("BBBB", data, cursor)
        palette.append((red, green, blue))
        cursor += 4
    top_down = height < 0
    height = abs(height)
    if bits == 4:
        row_raw = (width + 1) // 2
    elif bits == 1:
        row_raw = (width + 7) // 8
    else:
        row_raw = width
    stride = (row_raw + 3) & ~3
    indices = [0] * (width * height)
    pixel_data = data[off_bits:]
    for row in range(height):
        src_row = row if top_down else (height - 1 - row)
        offset = src_row * stride
        chunk = pixel_data[offset : offset + stride]
        if bits == 8:
            for x in range(width):
                indices[row * width + x] = chunk[x]
        elif bits == 4:
            for x in range(width):
                byte = chunk[x // 2]
                indices[row * width + x] = (byte >> 4) if x % 2 == 0 else (byte & 0x0F)
        else:
            for x in range(width):
                byte = chunk[x // 8]
                bit = 7 - (x % 8)
                indices[row * width + x] = (byte >> bit) & 1
    return {
        "width": width,
        "height": height,
        "bits": bits,
        "palette": palette,
        "indices": indices,
        "bi_size": bi_size,
        "compression": compression,
        "clr_used": ncolors,
        "file_size": len(data),
    }


def write_preview_gif(path, frames, chroma_rgb, duration=100):
    images = []
    for frame in frames:
        rgb = Image.new("RGB", frame.size, chroma_rgb)
        rgb.paste(frame.convert("RGB"), mask=frame.split()[-1])
        images.append(rgb.convert("P", dither=Image.Dither.NONE, palette=Image.Palette.ADAPTIVE))
    if not images:
        return
    images[0].save(
        path,
        save_all=True,
        append_images=images[1:],
        loop=0,
        duration=duration,
        disposal=2,
    )


def bmp_to_preview(path, tile, out_gif=None, duration=100):
    info = read_bmp3(path)
    frames = slice_bmp_frames(info, tile)
    chroma = info["palette"][0] if info["palette"] else MAGENTA
    rgba_frames = []
    for frame in frames:
        image = Image.new("RGBA", (tile, tile), (0, 0, 0, 0))
        pixels = image.load()
        for y in range(tile):
            for x in range(tile):
                index = frame[y * tile + x]
                color = info["palette"][index]
                alpha = 0 if index == 0 else 255
                pixels[x, y] = (color[0], color[1], color[2], alpha)
        rgba_frames.append(image)
    out = Path(out_gif) if out_gif else Path(path).with_name(Path(path).stem + "_preview.gif")
    write_preview_gif(out, rgba_frames, chroma, duration=duration)
    return out


def slice_bmp_frames(info, tile):
    width, height = info["width"], info["height"]
    if width % tile or height % tile:
        raise SpriteError("BMP %sx%s is not divisible by tile %s" % (width, height, tile))
    cols = width // tile
    rows = height // tile
    frames = []
    for row in range(rows):
        for col in range(cols):
            cell = []
            for y in range(tile):
                src_y = row * tile + y
                start = src_y * width + col * tile
                cell.extend(info["indices"][start : start + tile])
            frames.append(cell)
    return frames


def evaluate_sheet(bmp_path, aligned, analyses, align_meta, chroma_rgb, sample_meta, tile, palette):
    info = read_bmp3(bmp_path)
    width, height = info["width"], info["height"]
    ncolors = len(info["palette"])
    bits = info["bits"]
    bitmap_bytes = int(math.ceil(width * height * bits / 8.0))
    gates = {
        "divisible": (width % tile == 0 and height % tile == 0),
        "indexed": bits in (1, 4, 8) and ncolors <= 256,
        "trans0": info["palette"][0] == chroma_rgb,
        "bmp3": info["bi_size"] == 40 and info["compression"] == 0,
        "ram": bitmap_bytes <= MAX_BITMAP_BYTES,
        "pixels": (width * height) <= MAX_PIXELS,
    }
    valid = [item for item in analyses if item]
    pre_xs = [item["hip_x"] for item in valid]
    pre_ys = [item["ground_y"] for item in valid]
    pre_jitter = _stddev(pre_xs) + _stddev(pre_ys)
    # Convert original-pixel jitter into final-tile pixels.
    if valid and align_meta.get("max_h"):
        pre_jitter_tile = pre_jitter * (tile / float(max(align_meta["max_h"], 1)))
    else:
        pre_jitter_tile = pre_jitter
    post = [item for item in align_meta.get("post_anchors", []) if item]
    post_xs = [item.get("hip_x", tile / 2.0) for item in post]
    post_ys = [item.get("ground_y", tile - 1) for item in post]
    post_jitter = _stddev(post_xs) + _stddev(post_ys)

    occupancies = []
    for frame in aligned:
        opaque = 0
        pixels = frame.load()
        width_f, height_f = frame.size
        for y in range(height_f):
            for x in range(width_f):
                if pixels[x, y][3] > OPAQUE_ALPHA:
                    opaque += 1
        occupancies.append(opaque / float(width_f * height_f))
    occupancy = sum(occupancies) / float(len(occupancies) or 1)

    loop_ssim = _rgb_similarity(aligned[0], aligned[-1]) if aligned else 0.0
    adj = []
    for index in range(1, len(aligned)):
        adj.append(_rgb_similarity(aligned[index - 1], aligned[index]))
    adj_ssim = sum(adj) / float(len(adj) or 1)
    mid = aligned[len(aligned) // 2] if aligned else None
    mid_contrast = (1.0 - _rgb_similarity(aligned[0], mid)) if mid is not None else 0.0
    unique_colors = len({index for index in info["indices"] if index})
    used_index0 = any(index == 0 for index in info["indices"])
    gates["clip_frac"] = occupancy > 0.0
    gates["trans0_used"] = used_index0

    scores = {
        "pre_jitter": round(pre_jitter_tile, 3),
        "post_jitter": round(post_jitter, 3),
        "occupancy": round(occupancy, 3),
        "loop_ssim": round(loop_ssim, 3),
        "adj_ssim": round(adj_ssim, 3),
        "mid_contrast": round(mid_contrast, 3),
        "unique_colors": unique_colors,
        "bitmap_bytes": bitmap_bytes,
        "file_size": info["file_size"],
        "bits": bits,
        "period": sample_meta.get("period"),
    }
    hints = []
    if scores["pre_jitter"] > 2.0:
        hints.append("camera or character is translating; regenerate a locked in-place clip")
    if scores["loop_ssim"] < 0.80:
        hints.append("first/last poses differ; prompt for a seamless loop or use --sample loop")
    if scores["adj_ssim"] > 0.96:
        hints.append("adjacent frames are almost identical; try fewer --frames")
    if scores["adj_ssim"] < 0.65:
        hints.append("frames jump too hard; try a slower clip or more --frames")
    if occupancy < 0.18:
        hints.append("character is tiny in the tile; generate a closer full-body shot")
    if occupancy > 0.80:
        hints.append("character is cramped; leave more margin in the source clip")
    composite = _composite_score(scores, gates)
    return {
        "gates": gates,
        "scores": scores,
        "hints": hints,
        "composite": round(composite, 3),
        "pass": all(gates.values()),
    }


def _stddev(values):
    if len(values) < 2:
        return 0.0
    mean = sum(values) / float(len(values))
    var = sum((value - mean) ** 2 for value in values) / float(len(values))
    return math.sqrt(var)


def _rgb_similarity(left, right):
    a = left.convert("RGB").resize((32, 32), Image.Resampling.NEAREST)
    b = right.convert("RGB").resize((32, 32), Image.Resampling.NEAREST)
    pa = _image_data(a)
    pb = _image_data(b)
    total = 0.0
    for ca, cb in zip(pa, pb):
        total += abs(ca[0] - cb[0]) + abs(ca[1] - cb[1]) + abs(ca[2] - cb[2])
    max_total = 255.0 * 3 * len(pa)
    return 1.0 - (total / max_total if max_total else 1.0)


def _composite_score(scores, gates):
    if not all(gates[key] for key in ("divisible", "indexed", "trans0", "bmp3", "ram")):
        return 0.0
    loop = _clamp(scores["loop_ssim"])
    jitter = _clamp(1.0 - min(scores["post_jitter"], 4.0) / 4.0)
    palette = 1.0 if 6 <= scores["unique_colors"] <= 16 else 0.45
    uniqueness = 1.0 if 0.65 <= scores["adj_ssim"] <= 0.96 else 0.4
    return 0.35 * loop + 0.25 * jitter + 0.15 * palette + 0.25 * uniqueness


def _clamp(value):
    if value < 0:
        return 0.0
    if value > 1:
        return 1.0
    return value


def build_demo_gif(path, size=64, nframes=24, duration=80):
    """In-place walk cycle on magenta. Used by tests and the agent loop fixture."""
    frames = []
    ground = size - 6
    for index in range(nframes):
        phase = 2.0 * math.pi * index / nframes
        image = Image.new("RGB", (size, size), MAGENTA)
        draw = ImageDraw.Draw(image)
        bob = int(round(math.sin(phase * 2.0) * 2))
        lean = int(round(math.sin(phase) * 3))
        hip_x = size // 2 + lean
        hip_y = ground - 12 + bob
        head_r = 6
        head_y = hip_y - 18
        draw.ellipse(
            (hip_x - head_r, head_y - head_r, hip_x + head_r, head_y + head_r),
            fill=(240, 200, 160),
        )
        draw.rectangle((hip_x - 7, head_y - 8, hip_x + 7, head_y - 3), fill=(180, 40, 40))
        draw.rectangle((hip_x - 6, head_y + 4, hip_x + 6, hip_y + 2), fill=(40, 90, 180))
        draw.rectangle((hip_x - 6, hip_y - 2, hip_x + 6, hip_y + 2), fill=(220, 180, 40))
        for sign in (-1, 1):
            swing = math.sin(phase) * 14 * sign
            planted = sign * math.sin(phase) >= 0
            foot_x = hip_x + int(round(swing))
            foot_y = ground if planted else ground - 10
            draw.line((hip_x, hip_y, foot_x, foot_y), fill=(30, 30, 50), width=3)
            draw.ellipse((foot_x - 3, foot_y - 2, foot_x + 5, foot_y + 2), fill=(30, 30, 50))
            arm_x = hip_x + int(round(-swing * 0.75))
            arm_y = hip_y - 4 + (0 if planted else 6)
            draw.line((hip_x, hip_y - 10, arm_x, arm_y), fill=(40, 90, 180), width=3)
        frames.append(image)
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(
        out,
        save_all=True,
        append_images=frames[1:],
        loop=0,
        duration=duration,
        disposal=2,
    )
    return out


def info_report(path, tile=None):
    info = read_bmp3(path)
    width, height = info["width"], info["height"]
    guessed = tile
    if guessed is None:
        if height in (8, 16, 32) and width % height == 0:
            guessed = height
        elif width in (8, 16, 32) and height % width == 0:
            guessed = width
        else:
            guessed = 16
    bits = info["bits"]
    bitmap_bytes = int(math.ceil(width * height * bits / 8.0))
    frames = (width // guessed) * (height // guessed) if guessed else 0
    return {
        "path": str(path),
        "width": width,
        "height": height,
        "tile": guessed,
        "frames": frames,
        "bits": bits,
        "colors": info["clr_used"],
        "palette0": "#%02X%02X%02X" % info["palette"][0],
        "divisible": (width % guessed == 0 and height % guessed == 0),
        "bitmap_bytes": bitmap_bytes,
        "file_size": info["file_size"],
        "bmp3": info["bi_size"] == 40 and info["compression"] == 0,
    }
