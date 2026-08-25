# SPDX-FileCopyrightText: 2026 grogking
#
# SPDX-License-Identifier: MIT

"""Enhance a picture on its existing pixel grid.

Nothing here changes width or height. The usual upscalers (hqx, xBR, AI
super-res) invent new pixels; this path spends the same pixels more carefully:

* collapse integer-nearest zoom so work happens on the real pixel-art grid
* punch contrast / vibrance / unsharp on that grid
* blend a mid-color into staircase jaggies (1px anti-alias)
* ordered-dither only the flat regions, so walls get gradients and buttons stay
  solid
* optional 1px highlight glow for screens and lamps
* optional Floyd-Steinberg onto RGB565 or an indexed BMP for CircuitPython

The file you write is the same size as the file you opened.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter


DEMO_SIZE = (160, 100)

BAYER4 = (
    (0, 8, 2, 10),
    (12, 4, 14, 6),
    (3, 11, 1, 9),
    (15, 7, 13, 5),
)


def _s_curve_lut(amount):
    lut = []
    for i in range(256):
        x = i / 255.0
        y = x * x * (3.0 - 2.0 * x)
        z = x * (1.0 - amount) + y * amount
        lut.append(int(max(0, min(255, z * 255 + 0.5))))
    return lut


def _clamp8(value):
    if value < 0:
        return 0
    if value > 255:
        return 255
    return int(value)


def _luma(pixel):
    return (299 * pixel[0] + 587 * pixel[1] + 114 * pixel[2]) // 1000


def _dist2(a, b):
    dr = a[0] - b[0]
    dg = a[1] - b[1]
    db = a[2] - b[2]
    return dr * dr + dg * dg + db * db


def _lerp(a, b, t):
    return (
        _clamp8(a[0] + (b[0] - a[0]) * t),
        _clamp8(a[1] + (b[1] - a[1]) * t),
        _clamp8(a[2] + (b[2] - a[2]) * t),
    )


def _screen_blend(base, overlay):
    inverted = ImageChops.multiply(ImageChops.invert(base), ImageChops.invert(overlay))
    return ImageChops.invert(inverted)


def to_rgb(image):
    """Flatten any mode onto black and return RGB."""
    if image.mode == "RGB":
        return image.copy()
    if image.mode == "RGBA":
        ground = Image.new("RGBA", image.size, (0, 0, 0, 255))
        return Image.alpha_composite(ground, image).convert("RGB")
    if image.mode == "P":
        return image.convert("RGBA").convert("RGB")
    return image.convert("RGB")


def detect_pixel_scale(image, max_scale=8):
    """Return N if the picture is N× nearest-neighbor zoomed pixel art."""
    rgb = to_rgb(image)
    width, height = rgb.size
    pixels = rgb.load()
    total = width * height
    for scale in range(max_scale, 1, -1):
        if width % scale or height % scale:
            continue
        mismatches = 0
        limit = max(8, total // 50)
        ok = True
        for top in range(0, height, scale):
            for left in range(0, width, scale):
                origin = pixels[left, top]
                for y in range(top, top + scale):
                    for x in range(left, left + scale):
                        if pixels[x, y] != origin:
                            mismatches += 1
                            if mismatches > limit:
                                ok = False
                                break
                    if not ok:
                        break
                if not ok:
                    break
            if not ok:
                break
        if ok:
            return scale
    return 1


def collapse_integer_scale(image):
    """Work on the native pixel-art grid. Output size is restored later."""
    scale = detect_pixel_scale(image)
    rgb = to_rgb(image)
    if scale == 1:
        return rgb, 1
    width, height = rgb.size
    native = rgb.resize((width // scale, height // scale), Image.Resampling.NEAREST)
    return native, scale


def restore_integer_scale(image, scale):
    if scale <= 1:
        return image
    width, height = image.size
    return image.resize((width * scale, height * scale), Image.Resampling.NEAREST)


def apply_vibrance(image, amount):
    if amount <= 0:
        return image
    hsv = image.convert("HSV")
    hue, sat, val = hsv.split()
    lut = []
    for i in range(256):
        s = i / 255.0
        # Boost mid saturations; leave already-hot LCARS oranges alone.
        s = s + amount * (1.0 - s) * s
        lut.append(_clamp8(s * 255))
    sat = sat.point(lut)
    return Image.merge("HSV", (hue, sat, val)).convert("RGB")


def apply_s_curve(image, amount):
    if amount <= 0:
        return image
    hsv = image.convert("HSV")
    hue, sat, val = hsv.split()
    val = val.point(_s_curve_lut(amount))
    return Image.merge("HSV", (hue, sat, val)).convert("RGB")


def anti_alias_jaggies(image, amount):
    """Mix a mid-color into staircase corners. Flat fills are left alone."""
    if amount <= 0:
        return image
    width, height = image.size
    src = image.load()
    out = image.copy()
    dst = out.load()
    threshold = 40 * 40
    for y in range(height):
        for x in range(width):
            color = src[x, y]
            neighbors = []
            if x > 0:
                neighbors.append(src[x - 1, y])
            if x + 1 < width:
                neighbors.append(src[x + 1, y])
            if y > 0:
                neighbors.append(src[x, y - 1])
            if y + 1 < height:
                neighbors.append(src[x, y + 1])
            diffs = [n for n in neighbors if _dist2(n, color) > threshold]
            if len(diffs) < 2:
                continue
            avg = (
                sum(p[0] for p in diffs) / len(diffs),
                sum(p[1] for p in diffs) / len(diffs),
                sum(p[2] for p in diffs) / len(diffs),
            )
            dst[x, y] = _lerp(color, avg, amount)
    return out


def dither_flat_regions(image, strength):
    """Bayer-hatch gradients between flats. Solid saturated buttons stay put."""
    if strength <= 0:
        return image
    blur = image.filter(ImageFilter.BoxBlur(2))
    width, height = image.size
    src = image.load()
    soft_px = blur.load()
    out = image.copy()
    dst = out.load()
    amount = min(1.0, strength / 16.0)
    for y in range(height):
        for x in range(width):
            orig = src[x, y]
            soft = soft_px[x, y]
            t = BAYER4[y & 3][x & 3] / 15.0
            sat = max(orig) - min(orig[:3])
            diff = _dist2(orig, soft)
            if diff > 36:
                dst[x, y] = _lerp(orig, soft, (0.2 + 0.7 * t) * amount)
                continue
            if sat > 48:
                continue
            bias = (t - 0.5) * strength
            dst[x, y] = (
                _clamp8(orig[0] + bias),
                _clamp8(orig[1] + bias),
                _clamp8(orig[2] + bias),
            )
    return out


def add_highlight_glow(image, amount, threshold=188):
    """1px bloom on lamps and screens. Does not grow the canvas."""
    if amount <= 0:
        return image
    glow = Image.new("RGB", image.size, (0, 0, 0))
    src = image.load()
    dst = glow.load()
    width, height = image.size
    for y in range(height):
        for x in range(width):
            pixel = src[x, y]
            if _luma(pixel) >= threshold:
                dst[x, y] = pixel
    glow = glow.filter(ImageFilter.BoxBlur(1))
    screened = _screen_blend(image, glow)
    return Image.blend(image, screened, amount)


def quantize_rgb565(image, dither=True):
    """Same pixels, 16-bit color. Good for TFT / RGB-matrix bit depth."""
    width, height = image.size
    rgb = [list(pixel[:3]) for pixel in image.getdata()]

    def at(x, y):
        return y * width + x

    def quantize_channel(value, bits):
        value = max(0.0, min(255.0, float(value)))
        levels = (1 << bits) - 1
        q = int(round(value / 255.0 * levels))
        q = max(0, min(levels, q))
        return q * 255 // levels

    for y in range(height):
        for x in range(width):
            i = at(x, y)
            red, green, blue = rgb[i]
            nr = quantize_channel(red, 5)
            ng = quantize_channel(green, 6)
            nb = quantize_channel(blue, 5)
            if dither:
                er = red - nr
                eg = green - ng
                eb = blue - nb
                for dx, dy, weight in (
                    (1, 0, 7 / 16),
                    (-1, 1, 3 / 16),
                    (0, 1, 5 / 16),
                    (1, 1, 1 / 16),
                ):
                    xx = x + dx
                    yy = y + dy
                    if 0 <= xx < width and 0 <= yy < height:
                        j = at(xx, yy)
                        rgb[j][0] += er * weight
                        rgb[j][1] += eg * weight
                        rgb[j][2] += eb * weight
            rgb[i] = [nr, ng, nb]
    out = Image.new("RGB", (width, height))
    out.putdata(
        [(_clamp8(p[0]), _clamp8(p[1]), _clamp8(p[2])) for p in rgb]
    )
    return out


def quantize_palette(image, colors):
    return image.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG)


def enhance_image(
    image,
    contrast=0.34,
    vibrance=0.36,
    sharpen=0.7,
    aa=0.38,
    dither=20,
    glow=0.36,
    detect_scale=True,
    rgb565=False,
    palette=None,
):
    """Return an enhanced copy. Size always matches the input."""
    original_size = image.size
    working = to_rgb(image)
    scale = 1
    if detect_scale:
        working, scale = collapse_integer_scale(working)

    working = apply_s_curve(working, contrast)
    working = apply_vibrance(working, vibrance)
    if sharpen > 0:
        percent = int(sharpen * 140)
        working = working.filter(
            ImageFilter.UnsharpMask(radius=1, percent=percent, threshold=2)
        )
        working = ImageEnhance.Contrast(working).enhance(1.0 + sharpen * 0.12)
    working = anti_alias_jaggies(working, aa)
    working = dither_flat_regions(working, dither)
    working = add_highlight_glow(working, glow)
    if rgb565:
        working = quantize_rgb565(working, dither=True)
    if palette:
        working = quantize_palette(working, int(palette)).convert("RGB")

    working = restore_integer_scale(working, scale)
    if working.size != original_size:
        working = working.resize(original_size, Image.Resampling.NEAREST)
    return working


def mean_saturation(image):
    hsv = to_rgb(image).convert("HSV")
    sat = list(hsv.split()[1].getdata())
    if not sat:
        return 0.0
    return sum(sat) / (len(sat) * 255.0)


def unique_colors(image):
    return len(set(to_rgb(image).getdata()))


def build_demo_bridge(size=DEMO_SIZE):
    """Flat, jaggy 16-bit-style bridge used as the before fixture."""
    if size != DEMO_SIZE:
        native = build_demo_bridge(DEMO_SIZE)
        return native.resize(size, Image.Resampling.NEAREST)
    width, height = size
    im = Image.new("RGB", size, (18, 26, 40))
    draw = ImageDraw.Draw(im)

    # Two-tone walls so the hatch has a slope to invent.
    draw.rectangle((0, 0, width - 1, height - 1), fill=(18, 26, 40))
    draw.rectangle((0, 48, width - 1, height - 1), fill=(14, 20, 32))

    # Ceiling rib + lamps.
    draw.rectangle((0, 0, width - 1, 11), fill=(30, 40, 56))
    draw.rectangle((0, 11, width - 1, 13), fill=(22, 30, 44))
    for cx in (22, 80, 138):
        draw.rectangle((cx - 12, 2, cx + 12, 7), fill=(226, 232, 240))
        draw.rectangle((cx - 10, 3, cx + 10, 6), fill=(248, 250, 252))

    # Side bulkheads.
    draw.polygon([(0, 14), (14, 14), (6, height - 1), (0, height - 1)], fill=(24, 32, 46))
    draw.polygon(
        [(width - 1, 14), (width - 15, 14), (width - 7, height - 1), (width - 1, height - 1)],
        fill=(24, 32, 46),
    )

    # Left monitor: top-down saucer schematic.
    draw.rectangle((10, 14, 46, 44), fill=(6, 8, 12))
    draw.rectangle((12, 16, 44, 42), fill=(52, 58, 66))
    draw.ellipse((16, 18, 40, 34), fill=(168, 174, 182))
    draw.ellipse((22, 22, 34, 30), fill=(88, 94, 104))
    draw.rectangle((26, 32, 30, 40), fill=(130, 136, 144))
    draw.rectangle((14, 28, 18, 32), fill=(130, 136, 144))
    draw.rectangle((38, 28, 42, 32), fill=(130, 136, 144))

    # Right monitor: side-profile schematic.
    draw.rectangle((width - 47, 14, width - 11, 44), fill=(6, 8, 12))
    draw.rectangle((width - 45, 16, width - 13, 42), fill=(52, 58, 66))
    draw.ellipse((width - 40, 18, width - 22, 28), fill=(168, 174, 182))
    draw.ellipse((width - 34, 26, width - 20, 38), fill=(130, 136, 144))
    draw.rectangle((width - 28, 22, width - 25, 30), fill=(88, 94, 104))
    draw.rectangle((width - 18, 22, width - 14, 36), fill=(150, 156, 164))

    # Main viewscreen (blank, blue bezel).
    draw.rectangle((50, 13, 109, 45), fill=(10, 28, 48))
    draw.rectangle((52, 15, 107, 43), fill=(0, 0, 0))

    # LCARS strips under the screens.
    draw.rectangle((10, 46, width - 11, 60), fill=(40, 32, 46))
    colors = (
        (214, 52, 46),
        (232, 138, 36),
        (240, 198, 64),
        (42, 158, 206),
        (214, 52, 46),
        (232, 138, 36),
        (42, 158, 206),
        (240, 198, 64),
    )
    x = 12
    while x < width - 14:
        color = colors[(x // 6) % len(colors)]
        bw = 4 if (x // 6) % 3 else 7
        draw.rectangle((x, 48, min(x + bw, width - 14), 53), fill=color)
        draw.rectangle((x, 55, min(x + 3, width - 14), 58), fill=colors[(x // 5 + 3) % len(colors)])
        x += bw + 2

    # Red railing (chunky curve).
    draw.rectangle((10, 62, 56, 66), fill=(188, 32, 40))
    draw.rectangle((104, 62, width - 11, 66), fill=(188, 32, 40))
    draw.rectangle((50, 64, 64, 68), fill=(188, 32, 40))
    draw.rectangle((96, 64, 110, 68), fill=(188, 32, 40))

    # Chairs.
    for left in (16, 70, 122):
        draw.rectangle((left + 3, 70, left + 15, 74), fill=(64, 72, 84))
        draw.rectangle((left, 74, left + 18, 90), fill=(92, 100, 112))
        draw.rectangle((left + 2, 88, left + 16, 94), fill=(70, 78, 90))

    # Center console + radar.
    draw.rectangle((58, 80, 102, 98), fill=(42, 52, 68))
    draw.ellipse((69, 82, 91, 97), fill=(16, 40, 78))
    draw.ellipse((73, 85, 87, 95), fill=(52, 150, 230))
    draw.point((80, 90), fill=(230, 244, 255))
    for i, color in enumerate(((214, 52, 46), (232, 138, 36), (42, 158, 206), (240, 198, 64))):
        draw.rectangle((60 + i * 10, 80, 67 + i * 10, 83), fill=color)

    # Floor bands (flat → dithered slope after enhance).
    draw.rectangle((12, 92, width - 13, 95), fill=(28, 20, 36))
    draw.rectangle((12, 96, width - 13, height - 1), fill=(20, 14, 26))
    return im


def side_by_side(before, after):
    """Preview only. The enhanced file itself stays at the original size."""
    before = to_rgb(before)
    after = to_rgb(after)
    if before.size != after.size:
        raise ValueError("compare images must be the same size")
    width, height = before.size
    strip = Image.new("RGB", (width * 2 + 1, height), (0, 0, 0))
    strip.paste(before, (0, 0))
    strip.paste(after, (width + 1, 0))
    return strip


def save_image(image, path, palette=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix.lower() == ".bmp" and palette:
        indexed = quantize_palette(to_rgb(image), int(palette))
        indexed.save(path, format="BMP")
        return indexed
    if path.suffix.lower() == ".bmp":
        to_rgb(image).save(path, format="BMP")
        return image
    to_rgb(image).save(path)
    return image


def enhance_file(source, dest, compare=None, **opts):
    source = Path(source)
    dest = Path(dest)
    with Image.open(source) as opened:
        original = opened.copy()
    enhanced = enhance_image(original, **opts)
    palette = opts.get("palette")
    save_image(enhanced, dest, palette=palette)
    report = {
        "source": str(source),
        "dest": str(dest),
        "width": original.size[0],
        "height": original.size[1],
        "size_unchanged": enhanced.size == original.size,
        "pixel_scale": detect_pixel_scale(original) if opts.get("detect_scale", True) else 1,
        "colors_before": unique_colors(original),
        "colors_after": unique_colors(enhanced),
        "saturation_before": round(mean_saturation(original), 4),
        "saturation_after": round(mean_saturation(enhanced), 4),
    }
    if compare:
        save_image(side_by_side(to_rgb(original), enhanced), compare)
        report["compare"] = str(compare)
    return report
