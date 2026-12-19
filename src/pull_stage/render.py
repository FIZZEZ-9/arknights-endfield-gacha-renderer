"""Skia port of the endfield-plugin settlement template (AGPL-3.0)."""

from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
import logging
from math import isfinite
from pathlib import Path
import struct
from threading import Lock

import cv2
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, PngImagePlugin
import skia

try:
    from isal import isal_zlib
except ImportError:
    isal_zlib = None

from .art import prepare_card
from .customize import DEFAULT_MICROTEXT, check_text, draw_microtext, output_width, read_font, read_icon


logger = logging.getLogger(__name__)
CARD_COUNT = 10
STAGE_WIDTH = 1600
OUTPUT_SCALE = 2
STAR_COUNT = {"R": 3, "SR": 4, "SSR": 5, "SP": 6, "UR": 7}
SCREEN_BOTTOM = 696
FOOT_DEPTH = 18
SCREEN_REFLECTION_BLUR_GROWTH = .42
SHOE_REFLECTION_BLUR_GROWTH = .15
HEIGHT = 813
RGBA = skia.ColorType.kRGBA_8888_ColorType
CUBIC = skia.SamplingOptions(skia.CubicResampler.Mitchell())
ART_LIGHT = {
    "R": ("25426c00", "25426c1f", "335c9b70", "4f7fceca", "83a4e5", "b7ccf4"),
    "SR": ("492d6800", "492d6828", "56328882", "7044bbcf", "9675db", "bda6ef"),
    "SSR": ("dfb92b00", "d9ad1d0e", "c7a02483", "ffe370"),
    "SP": ("ed602b00", "ed602b26", "f4743c82", "ff9e58"),
    "UR": ("39d6b500", "39d6b526", "52e2ba82", "93f6d5"),
}


def color(rgb: str) -> int:
    return skia.ColorSetARGB(int(rgb[6:] or "ff", 16), int(rgb[:2], 16), int(rgb[2:4], 16), int(rgb[4:6], 16))


def image(pixels: Image.Image | np.ndarray) -> skia.Image:
    return skia.Image.fromarray(np.asarray(pixels), colorType=RGBA)


def gradient(start, end, colors, stops, blend=skia.BlendMode.kSrcOver):
    shader = skia.GradientShader.MakeLinear(
        [skia.Point(*start), skia.Point(*end)], [color(value) for value in colors], list(stops),
    )
    return skia.Paint(Shader=shader, BlendMode=blend)


def vertical(canvas, width, top, bottom, colors, stops):
    canvas.drawRect(
        skia.Rect.MakeLTRB(0, top, width, bottom),
        gradient((0, top), (0, bottom), colors, stops),
    )


def radial(canvas, cx, cy, rx, ry, colors, stops):
    canvas.save()
    canvas.translate(cx, cy)
    canvas.scale(rx, ry)
    shader = skia.GradientShader.MakeRadial(
        skia.Point(0, 0), 1, [color(value) for value in colors], list(stops),
    )
    canvas.drawRect(skia.Rect.MakeLTRB(-1, -1, 1, 1), skia.Paint(Shader=shader))
    canvas.restore()


def blur_paint(sigma, alpha=1.0):
    return skia.Paint(Alphaf=alpha, ImageFilter=skia.ImageFilters.Blur(sigma, sigma))


@lru_cache(maxsize=1)
def template_credit() -> skia.Image:
    label = "Template: @QingYingX"
    font = ImageFont.load_default(size=12 * OUTPUT_SCALE)
    left, top, right, bottom = font.getbbox(label)
    layer = Image.new("RGBA", (right - left + 4, bottom - top + 4))
    ImageDraw.Draw(layer).text((2 - left, 2 - top), label, font=font, fill="#bcbcbc")
    return image(layer)


@lru_cache(maxsize=1)
def new_badge() -> skia.Image:
    """Reuse the Chromium version's glyph mask and per-stroke glow."""
    scale = 3
    font = ImageFont.load_default(size=21 * scale)
    bounds = [font.getbbox(letter, stroke_width=scale) for letter in "NEW"]
    top = min(box[1] for box in bounds)
    bottom = max(box[3] for box in bounds)
    padding = 8 * scale
    width = sum(right - left for left, _, right, _ in bounds) + 2 * (padding + scale)
    height = 104 * scale
    glyphs = Image.new("L", (width, height))
    brush = ImageDraw.Draw(glyphs)
    x = padding
    y = (height - (bottom - top)) // 2 - top
    for letter, (left, _, right, _) in zip("NEW", bounds):
        brush.text((x - left, y), letter, font=font, fill=255, stroke_width=scale)
        x += right - left + scale
    streaks = glyphs.filter(ImageFilter.GaussianBlur((1.15 * scale, 9 * scale)))
    halo = glyphs.filter(ImageFilter.GaussianBlur(2.6 * scale))
    glow = ImageChops.screen(streaks.point(lambda p: round(p * .63)),
                             halo.point(lambda p: round(p * .55)))
    core = glyphs.filter(ImageFilter.GaussianBlur(.42 * scale)).point(lambda p: round(p * .95))
    badge = Image.new("RGBA", glyphs.size, (255, 249, 240))
    badge.putalpha(ImageChops.screen(core, glow))
    return image(badge)


@lru_cache(maxsize=1)
def dot_tile() -> skia.Image:
    # Integrate a soft circle over each pixel rather than stamping square pixels.
    axis = (np.arange(0, 4 * 16, dtype=np.float32) + .5) / 16 - 1.5
    radius = np.hypot(axis[:, None], axis)
    alpha = np.clip((1.45 - radius) / (1.45 - .65), 0, 1)
    tile = np.full((4, 4, 4), (248, 243, 255, 255), dtype=np.uint8)
    tile[:, :, 3] = np.rint(alpha.reshape(4, 16, 4, 16).mean(axis=(1, 3)) * 255)
    return image(tile)


def draw_dots(canvas, width, rarity):
    top = round(SCREEN_BOTTOM * .49)
    bounds = skia.Rect.MakeLTRB(0, 0, width, SCREEN_BOTTOM - top)
    canvas.save()
    canvas.translate(0, top)
    canvas.saveLayer(bounds, None)
    shader = dot_tile().makeShader(skia.TileMode.kRepeat, skia.TileMode.kRepeat)
    canvas.drawRect(bounds, skia.Paint(Shader=shader, Alphaf=.38 if rarity in ("R", "SR") else .24))
    colors, stops = (
        (("00000000", "00000085", "000000be", "00000055"), (0, .40, .73, 1))
        if rarity in ("R", "SR") else (("00000000", "000000aa", "00000050"), (0, .54, 1))
    )
    canvas.drawRect(bounds, gradient((0, 0), (0, bounds.height()), colors, stops, skia.BlendMode.kDstIn))
    canvas.restore()
    canvas.restore()


def draw_ssr_background(canvas, width):
    vertical(canvas, width, 0, SCREEN_BOTTOM, ("6d5c10", "c5aa18", "e3c32a", "f3d34a"), (0, .16, .52, 1))
    bounds = skia.Rect.MakeWH(width, SCREEN_BOTTOM * .17)
    canvas.saveLayer(bounds, None)
    dots = dot_tile().makeShader(skia.TileMode.kRepeat, skia.TileMode.kRepeat)
    canvas.drawRect(bounds, skia.Paint(Shader=dots, Alphaf=.16))
    canvas.save()
    canvas.translate(width * .41, 0)
    canvas.scale(width * .34, bounds.height())
    falloff = skia.GradientShader.MakeRadial(
        skia.Point(0, 0), 1, [skia.ColorBLACK, color("000000aa"), skia.ColorTRANSPARENT], [0, .38, 1],
    )
    canvas.drawPaint(skia.Paint(Shader=falloff, BlendMode=skia.BlendMode.kDstIn))
    canvas.restore()
    canvas.restore()


@lru_cache(maxsize=1)
def star_art() -> skia.Image:
    size = 22 * OUTPUT_SCALE
    surface = skia.Surface(size, size)
    canvas = surface.getCanvas()
    canvas.clear(skia.ColorTRANSPARENT)
    canvas.scale(OUTPUT_SCALE, OUTPUT_SCALE)
    # An eight-point compass glint, drawn without an icon font or texture.
    path = skia.Path()
    path.moveTo(11, 1)
    for point in ((13, 7), (18, 4), (15, 9), (21, 11), (15, 13), (18, 18),
                  (13, 15), (11, 21), (9, 15), (4, 18), (7, 13), (1, 11),
                  (7, 9), (4, 4), (9, 7)):
        path.lineTo(*point)
    path.close()
    canvas.drawPath(path, skia.Paint(Color=color("fff9ebee"), AntiAlias=True))
    return surface.makeImageSnapshot()


def star_strip(rarity, icon=None):
    count = STAR_COUNT[rarity]
    pitch = 23 * OUTPUT_SCALE
    surface = skia.Surface((count - 1) * pitch + 22 * OUTPUT_SCALE, 22 * OUTPUT_SCALE)
    canvas = surface.getCanvas()
    canvas.clear(skia.ColorTRANSPARENT)
    star = star_art() if icon is None else image(icon)
    for offset in range(count):
        canvas.drawImage(star, offset * pitch, 0)
    return surface.makeImageSnapshot()


def draw_rarity_mark(canvas, width, strip):
    strip_width = min(strip.width() / OUTPUT_SCALE, width * .94)
    strip_height = strip.height() * strip_width / strip.width()
    bounds = skia.Rect.MakeXYWH((width - strip_width) / 2, SCREEN_BOTTOM - 48, strip_width, strip_height)
    canvas.drawImageRect(strip, bounds, CUBIC)
    inset = width * .085
    canvas.drawRect(
        skia.Rect.MakeLTRB(inset, SCREEN_BOTTOM - 12, width - inset, SCREEN_BOTTOM - 11),
        skia.Paint(Color=color("fff9e9aa")),
    )


def draw_portrait(canvas, bust, width, full_body, aligned):
    top = 0 if aligned else 42
    height = round(SCREEN_BOTTOM * (.76 if full_body else .84)) + (42 if aligned else 0)
    bounds = skia.Rect.MakeXYWH(0, top, width, height)
    canvas.save()
    canvas.clipRect(bounds)
    canvas.saveLayer(bounds, None)
    dest = bounds
    if not aligned:
        scale = max(width / bust.width(), height / bust.height())
        w, h = bust.width() * scale, bust.height() * scale
        dest = skia.Rect.MakeXYWH((width - w) / 2, top + (0 if full_body else (height - h) * .36), w, h)
    canvas.drawImageRect(bust, dest, CUBIC)
    stops = (0, .72, .81, 1) if aligned else (0, .66, .76, 1)
    canvas.drawRect(bounds, gradient(
        (0, top), (0, top + height), ("000000", "000000", "000000cc", "00000000"), stops, skia.BlendMode.kDstIn,
    ))
    canvas.restore()
    canvas.restore()


def draw_screen_light(surface, width, gpu_draw=None, backing=None):
    """Spread bright pixels across the display and into the side margins."""
    canvas = surface.getCanvas()
    screen = surface.makeImageSnapshot(skia.IRect.MakeWH(width * OUTPUT_SCALE, SCREEN_BOTTOM * OUTPUT_SCALE))
    # Work at quarter resolution. Silhouettes and the floor are composited later.
    small = skia.Surface(width // 4, SCREEN_BOTTOM // 4)
    small.getCanvas().drawImageRect(screen, skia.Rect.MakeWH(small.width(), small.height()), CUBIC)
    del screen
    rgb = small.makeImageSnapshot().toarray(colorType=RGBA)[:, :, :3].astype(np.float32) / 255
    luminance = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    emission = rgb * np.clip((luminance - .22) / .65, 0, 1)[:, :, None]
    near = cv2.GaussianBlur(emission, (0, 0), 1.3)
    far = cv2.GaussianBlur(emission, (0, 0), 4.8)
    glow = np.rint(39 * near + 34 * far).astype(np.uint8)
    if gpu_draw is not None:
        base = backing[:SCREEN_BOTTOM * OUTPUT_SCALE]
        order = cv2.COLOR_RGB2RGBA if surface.imageInfo().colorType() == RGBA else cv2.COLOR_RGB2BGRA
        lit = gpu_draw("bloom", base, cv2.cvtColor(glow, order), width)
        if lit is not None:
            surface.notifyContentWillChange(skia.Surface.kRetain_ContentChangeMode)
            base[:] = np.frombuffer(lit, np.uint8).reshape(base.shape)
            return
    bounds = skia.Rect.MakeWH(width, SCREEN_BOTTOM)
    canvas.drawImageRect(image(cv2.cvtColor(glow, cv2.COLOR_RGB2RGBA)), bounds, CUBIC,
                         skia.Paint(BlendMode=skia.BlendMode.kScreen))


def shade_stage_edges(canvas, width, gutter):
    # Fade across the outer bezel and the reflected light, before drawing the credit.
    reach = gutter + min(38, width * .028)
    for edge, direction in ((0, 1), (width, -1)):
        end = edge + direction * reach
        canvas.drawRect(skia.Rect.MakeLTRB(min(edge, end), 0, max(edge, end), HEIGHT), gradient(
            (edge, 0), (end, 0), ("000000ff", "00000085", "00000026", "00000000"),
            (0, gutter * .68 / reach, gutter / reach, 1),
        ))
    vertical(canvas, width, SCREEN_BOTTOM + FOOT_DEPTH, HEIGHT,
             ("00000000", "00000010", "0000004a"), (0, .55, 1))


def figure_rect(width, figure, foot):
    w, h = figure.width() / OUTPUT_SCALE, figure.height() / OUTPUT_SCALE
    return skia.Rect.MakeLTRB((width - w) / 2, foot - h, (width + w) / 2, foot)


def draw_contact(canvas, rect, figure):
    foot = rect.bottom() + 1
    dest = skia.Rect.MakeLTRB(rect.left(), foot - rect.height() * .12, rect.right(), foot)
    canvas.saveLayer(dest.makeOutset(8, 8), blur_paint(2.4, .8))
    canvas.drawImageRect(figure, dest, CUBIC, skia.Paint(ColorFilter=skia.ColorFilters.Blend(
        skia.ColorBLACK, skia.BlendMode.kSrcIn,
    )))
    canvas.drawRect(dest, gradient(
        (0, dest.top()), (0, foot), ("00000000", "00000000", "000000"),
        (0, .88, .99), skia.BlendMode.kDstIn,
    ))
    canvas.restore()


def perlin_noise(x, y, rng):
    """Sample a 2D grid of unit gradients with quintic interpolation."""
    ix, iy = np.floor(x).astype(np.int32), np.floor(y).astype(np.int32)
    dx, dy = (x - ix).astype(np.float32), (y - iy).astype(np.float32)
    ix -= ix.min()
    iy -= iy.min()
    angles = rng.uniform(0, 2 * np.pi, (iy.max() + 2, ix.max() + 2)).astype(np.float32)
    gx, gy = np.cos(angles), np.sin(angles)

    def fade(t):
        return t ** 3 * (t * (6 * t - 15) + 10)

    def dot(i, j):
        return gx[iy + j, ix + i] * (dx - i) + gy[iy + j, ix + i] * (dy - j)

    u, v = fade(dx), fade(dy)
    top = dot(0, 0) * (1 - u) + dot(1, 0) * u
    bottom = dot(0, 1) * (1 - u) + dot(1, 1) * u
    return top * (1 - v) + bottom * v


def diffuse_reflection(source, radius):
    """Interpolate horizontal/vertical Gaussian footprints at each ground sample."""
    edge = cv2.BORDER_REPLICATE
    result = source.copy()
    previous = source
    low = 0
    for high in (2, 6, 15, 32, 60):
        # Reduce large footprints before filtering; their fine detail is already lost.
        scale = max(1, high // 6)
        h, w = source.shape[:2]
        small = cv2.resize(source, (max(1, w // scale), max(1, h // scale)),
                           interpolation=cv2.INTER_AREA) if scale > 1 else source
        blurred = cv2.GaussianBlur(small, (0, 0), sigmaX=high / scale,
                                   sigmaY=.36 * high / scale, borderType=edge)
        if scale > 1:
            blurred = cv2.resize(blurred, (w, h), interpolation=cv2.INTER_LINEAR)
        weight = np.clip((radius - low) / (high - low), 0, 1)[:, :, None]
        result += (blurred - previous) * weight
        if radius.max() <= high:
            break
        low, previous = high, blurred
    return result


def projected_reflection_radius(x, y, width, roughness, *, contact_y, blur_growth):
    """Project a reflection cone onto a vertical plane at the contact line."""
    focal_length = 680.0
    pitch = np.deg2rad(25)
    sin_pitch, cos_pitch = np.sin(pitch), np.cos(pitch)
    optical_center_y = HEIGHT / 2
    ray_y = (y[:, :1] + SCREEN_BOTTOM - optical_center_y) / focal_length
    ray_x = (x[:1] - width / 2) / focal_length
    # Intersect the view ray with the ground at unit camera height. The
    # contact row locates the vertical reflector in the same camera space.
    ground_z = (cos_pitch - ray_y * sin_pitch) / (sin_pitch + ray_y * cos_pitch)
    plane_z = ground_z[contact_y, 0]
    # Reflecting the scene below the floor lets the ray keep traveling straight.
    # The ratio cancels the arbitrary camera height when projecting to pixels.
    travel_fraction = np.maximum(1 - ground_z / plane_z, 0)
    ray_length = np.sqrt(1 + ray_x ** 2 + ray_y ** 2)
    cone_slope = .09 + .12 * roughness ** 2
    return blur_growth * focal_length * travel_fraction * ray_length * cone_slope


def stage_noise(width, seed):
    """Generate this draw's puddles independently of the screen and character layers."""
    height = HEIGHT - SCREEN_BOTTOM
    # Sample relief on the ground plane. A patch of fixed world size grows
    # towards the camera, and its back edge is foreshortened at the screen.
    rng = np.random.default_rng(seed)
    y = np.arange(height, dtype=np.float32)[:, None]
    x = np.arange(width, dtype=np.float32)[None, :]
    depth = y / (height - 1)
    perspective = 1 / (1 + 1.45 * depth)
    u = (x - width / 2) * perspective
    v = y * perspective * 1.38
    basin = perlin_noise(u / 162, v / 12, rng)
    uneven = perlin_noise(u / 49, v / 3.6, rng)
    grit = perlin_noise(u / 9, v / 1.1, rng)
    return basin, uneven, grit


def draw_stage_floor(canvas, screen_strip, width, panels, noise, *, gpu_draw=None, seed=None):
    """Reflect the actual screen and feet across their respective contact lines."""
    height = HEIGHT - SCREEN_BOTTOM
    surface = skia.Surface(width, height)
    mirror = surface.getCanvas()
    mirror.save()
    mirror.translate(0, height)
    mirror.scale(1, -1)
    mirror.drawImageRect(screen_strip, skia.Rect.MakeWH(width, height), CUBIC)
    mirror.restore()
    screens = surface.makeImageSnapshot().toarray(colorType=RGBA)
    mirror.clear(skia.ColorTRANSPARENT)
    for left, right, _, figure in panels:
        if figure is None:
            continue
        mirror.save()
        mirror.translate(left, 2 * FOOT_DEPTH)
        mirror.scale(1, -1)
        mirror.drawImageRect(figure, figure_rect(right - left, figure, FOOT_DEPTH), CUBIC)
        mirror.restore()
    figures = surface.makeImageSnapshot().toarray(colorType=RGBA, alphaType=skia.AlphaType.kPremul_AlphaType)
    if gpu_draw is not None:
        rgba = gpu_draw("draw", screens, figures, seed)
        if rgba is not None:
            canvas.drawImage(image(rgba), 0, SCREEN_BOTTOM, skia.SamplingOptions(skia.FilterMode.kLinear))
            return
        noise = stage_noise(width, seed)
    screens = screens[:, :, :3].astype(np.float32)
    figures = figures.astype(np.float32) / 255

    y, x = np.indices((height, width), dtype=np.float32)
    depth = y / (height - 1)
    basin, uneven, grit = noise
    relief = basin + .32 * uneven + .085 * grit
    # Low hollows retain a smooth surface; a damp margin gives way to
    # exposed, rough material. Screen spill extends across all three.
    water = np.clip((.066 - .17 * depth - relief) / .115, 0, 1)
    water *= water * (3 - 2 * water)
    moisture = np.clip((.39 - relief) / .53, 0, 1)
    rough = 1 - water
    slope = rough * depth
    screen_sample = cv2.remap(screens, x + uneven * slope * 4, y + grit * slope,
                              cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    shoe_depth = np.maximum(y - FOOT_DEPTH, 0) / (height - 1 - FOOT_DEPTH)
    screen_radius = projected_reflection_radius(
        x, y, width, rough, contact_y=0, blur_growth=SCREEN_REFLECTION_BLUR_GROWTH,
    )
    shoe_radius = projected_reflection_radius(
        x, y, width, rough, contact_y=FOOT_DEPTH, blur_growth=SHOE_REFLECTION_BLUR_GROWTH,
    )
    # The same relief drives puddles, a thin film on their margins and dry ground.
    film = np.clip((moisture - .10) / .58, 0, 1)
    film = film * film * (3 - 2 * film)
    damp = rough * film
    dry = rough * (1 - film)
    screen_radius = np.hypot(screen_radius, 9 * damp)
    shoe_radius = np.hypot(shoe_radius, 3 * damp)
    screen = diffuse_reflection(screen_sample, screen_radius)
    feet = diffuse_reflection(figures, shoe_radius)
    # Shallow connected hollows keep some screen light farther into the
    # foreground. Dry gaps and damp margins share the same continuous terrain.
    hollow = np.clip((.12 - basin) / .42, 0, 1)
    decay = (1 - (.88 - .18 * hollow * moisture) * depth) ** 1.24
    grain = 2.8 * uneven + 2 * grit
    ground = np.array((8, 7, 13), dtype=np.float32) + grain[:, :, None]
    spill = (.10 + .20 * moisture + .09 * uneven) * decay
    specular = (.09 * moisture + .59 * water) * decay
    spill = spill * (1 - .72 * dry) + .14 * damp * decay
    specular *= 1 - .65 * rough
    rgb = ground + (screen - ground) * (spill + (1 - spill) * specular)[:, :, None]
    # Matte ground receives light from a neighborhood on the screen even
    # at contact. Keep the mirror component sharp across the same seam.
    broad_light = cv2.GaussianBlur(screen, (0, 0), sigmaX=14, sigmaY=4,
                                   borderType=cv2.BORDER_REPLICATE)
    rgb += (broad_light - screen) * (rough * spill * (1 - specular))[:, :, None]
    # A faint shadow of the reflected shoe remains on even a matte patch
    # right at contact; only smooth water carries it into the foreground.
    shoe_strength = (.74 * water + .18 * moisture +
                    .38 * np.exp(-shoe_depth * 13)) * (1 - .75 * shoe_depth)
    shoe_strength *= 1 - .67 * damp - .90 * dry
    strength = np.minimum(shoe_strength, .94)[:, :, None]
    rgb += (feet[:, :, :3] * 255 - rgb * feet[:, :, 3:4]) * strength
    soles = slice(FOOT_DEPTH, FOOT_DEPTH + 5)
    occlusion = figures[soles, :, 3].max(axis=0, keepdims=True)
    contact = cv2.GaussianBlur(occlusion, (0, 1), 3.4) * np.exp(-((y - FOOT_DEPTH) / 3.0) ** 2)
    rgb *= 1 - .45 * contact[:, :, None]
    rgba = cv2.cvtColor(np.rint(np.clip(rgb, 0, 255)).astype(np.uint8), cv2.COLOR_RGB2RGBA)
    canvas.drawImage(image(rgba), 0, SCREEN_BOTTOM, skia.SamplingOptions(skia.FilterMode.kLinear))


SETTLEMENT_RGB_LUT = (((np.arange(256) + 1) // 3) * 3).astype(np.uint8)


def _deflate_rows(rows, final):
    compressor = isal_zlib.compressobj(1, wbits=-15)
    mode = isal_zlib.Z_FINISH if final else isal_zlib.Z_SYNC_FLUSH
    return compressor.compress(rows) + compressor.flush(mode)


def _compress_rows(rows, workers):
    if workers is None or len(rows) < 3:
        return isal_zlib.compress(rows, 1)

    # Byte-aligned raw blocks share one zlib header and one checksum in the PNG.
    blocks = np.split(rows, [len(rows) // 3, 2 * len(rows) // 3])
    jobs = [workers.submit(_deflate_rows, block, i == 2) for i, block in enumerate(blocks)]
    checksum = struct.pack(">I", isal_zlib.adler32(rows))
    return b"\x78\x01" + b"".join(job.result() for job in jobs) + checksum


def encode_settlement_png(pixels: np.ndarray, workers=None) -> bytes:
    """Encode the final opaque settlement with at most one level of RGB error."""
    height, width = pixels.shape[:2]
    rgb = cv2.cvtColor(pixels, cv2.COLOR_RGBA2RGB)
    cv2.LUT(rgb, SETTLEMENT_RGB_LUT, dst=rgb)
    if isal_zlib is None:
        success, encoded = cv2.imencode(
            ".png", cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR),
            [cv2.IMWRITE_PNG_COMPRESSION, 1, cv2.IMWRITE_PNG_STRATEGY, cv2.IMWRITE_PNG_STRATEGY_RLE],
        )
        if not success:
            raise RuntimeError("Failed to encode the settlement PNG.")
        return encoded.tobytes()

    rgb = rgb.reshape(height, width * 3)
    # PNG Up filter. Subtraction wraps modulo 256, with a zero row above row 0.
    rows = np.empty((height, 1 + width * 3), dtype=np.uint8)
    rows[:, 0] = 2
    rows[0, 1:] = rgb[0]
    np.subtract(rgb[1:], rgb[:-1], out=rows[1:, 1:])

    output = BytesIO()
    output.write(b"\x89PNG\r\n\x1a\n")
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    PngImagePlugin.putchunk(output, b"IHDR", header)
    PngImagePlugin.putchunk(output, b"IDAT", _compress_rows(rows, workers))
    PngImagePlugin.putchunk(output, b"IEND")
    return output.getvalue()


def render_panel(bust, panel_width, rarity, full_body, aligned, strip):
    """Cache the opaque display before neighboring light and NEW are drawn."""
    surface = skia.Surface(panel_width * OUTPUT_SCALE, SCREEN_BOTTOM * OUTPUT_SCALE)
    canvas = surface.getCanvas()
    canvas.scale(OUTPUT_SCALE, OUTPUT_SCALE)
    if rarity == "R":
        vertical(canvas, panel_width, 0, SCREEN_BOTTOM, ("060910", "0e1520", "162437"), (0, .70, 1))
    elif rarity == "SR":
        vertical(canvas, panel_width, 0, SCREEN_BOTTOM, ("0d0a12", "17121f", "211931", "281e38"), (0, .4, .72, 1))
        radial(canvas, panel_width * .94, SCREEN_BOTTOM * .46, panel_width * .69, SCREEN_BOTTOM * .28,
               ("50358068", "50358000"), (0, 1))
        radial(canvas, panel_width * .08, SCREEN_BOTTOM * .37, panel_width * .78, SCREEN_BOTTOM * .26,
               ("57367e70", "57367e00"), (0, 1))
    elif rarity == "SSR":
        draw_ssr_background(canvas, panel_width)
    elif rarity == "UR":
        vertical(canvas, panel_width, 0, SCREEN_BOTTOM,
                 ("070e16", "0e1f29", "183837", "55ac96"), (0, .53, .76, 1))
    else:
        vertical(canvas, panel_width, 0, SCREEN_BOTTOM,
                 ("a84427", "c9502a", "ee632e", "ee632e"), (0, .34, .79, 1))
    draw_portrait(canvas, bust, panel_width, full_body, aligned)
    if rarity in ("R", "SR"):
        fade_height = 215 if rarity == "SR" else 180
        vertical(canvas, panel_width, SCREEN_BOTTOM - fade_height, SCREEN_BOTTOM,
                 ART_LIGHT[rarity], (0, .21, .48, .71, .90, 1))
    else:
        stops = (0, .26, .66, 1) if rarity == "SSR" else (0, .25, .64, 1)
        vertical(canvas, panel_width, SCREEN_BOTTOM * .47, SCREEN_BOTTOM, ART_LIGHT[rarity], stops)
    draw_dots(canvas, panel_width, rarity)
    draw_rarity_mark(canvas, panel_width, strip)
    return surface.makeImageSnapshot()


@dataclass(frozen=True, slots=True)
class Card:
    art: str | Path
    rarity: str
    layout: str = "auto"
    is_new: bool = False
    height_cm: float | None = None
    microtext: str | None = None

    def __post_init__(self):
        if self.microtext is not None:
            check_text(self.microtext)
        if self.rarity not in STAR_COUNT:
            raise ValueError(f"Unknown rarity: {self.rarity!r}")
        if self.layout not in ("auto", "portrait", "full"):
            raise ValueError(f"Unknown layout: {self.layout!r}")
        if not isinstance(self.is_new, bool):
            raise ValueError("is_new must be a boolean")
        if self.height_cm is not None and (
            type(self.height_cm) not in (int, float) or not isfinite(self.height_cm) or self.height_cm <= 0
        ):
            raise ValueError("height_cm must be a finite positive number")


class Renderer:
    """Reuse prepared panels across draws. Use as a context manager to release workers."""

    def __init__(
        self, *, cache_dir: str | Path | None = None, screen_light=True, gpu=False,
        assets_dir: str | Path | None = None, microtext: str = DEFAULT_MICROTEXT,
        resolution: str | int | None = None, scale: float | None = None,
    ):
        self.width = output_width(resolution, scale)
        check_text(microtext)
        self.microtext = microtext
        self.face = None
        self.badge = new_badge()
        icons = {}
        if assets_dir is not None:
            root = Path(assets_dir)
            if not root.is_dir():
                raise ValueError(f"Assets directory not found: {root}")
            size = (22 * OUTPUT_SCALE,) * 2
            common = read_icon(root / "star.png", size)
            for rank in STAR_COUNT:
                icons[rank] = read_icon(root / f"star-{rank}.png", size) or common
            badge = read_icon(root / "new.png", (270, 120))
            if badge is not None:
                self.badge = image(badge)
            self.face = read_font(root / "font.ttf")
        self.strips = {rank: star_strip(rank, icons.get(rank)) for rank in STAR_COUNT}
        self.art_cache = Path(cache_dir).resolve() if cache_dir is not None else None
        self.screen_light = screen_light
        self.lock = Lock()
        self.closed = False
        self.prepare = lru_cache(maxsize=96)(self._prepare)
        self.workers = ThreadPoolExecutor(max_workers=3, thread_name_prefix="stage-art")
        # EGL contexts must be created, used and released on their owning thread.
        self.gpu_worker = None
        self.gpu = None
        if gpu:
            self.gpu_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="stage-egl")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    @staticmethod
    def _create_gpu():
        from .gpu_floor import FloorGPU
        return FloorGPU()

    def _stop_gpu(self):
        worker, self.gpu_worker = self.gpu_worker, None
        if worker is None:
            return
        try:
            if self.gpu is not None and self.gpu.exception() is None:
                worker.submit(self.gpu.result().close).result()
        except Exception:
            logger.exception("Failed to release GPU resources")
        finally:
            self.gpu = None
            worker.shutdown()

    def _draw_gpu(self, method, *args):
        if self.gpu_worker is None:
            return None
        try:
            operation = getattr(self.gpu.result(), method)
            return self.gpu_worker.submit(operation, *args).result()
        except Exception:
            logger.exception("GPU rendering disabled, retrying on CPU")
            self._stop_gpu()
            return None

    def _prepare(self, path, layout, rarity, width, height_cm, _mtime_ns, _size):
        bust, figure, aligned = prepare_card(
            path, layout, rarity, width, density=OUTPUT_SCALE, height_cm=height_cm, cache_dir=self.art_cache,
        )
        screen = render_panel(image(bust), width, rarity, figure is not None, aligned, self.strips[rarity])
        return screen, image(figure) if figure is not None else None

    def _png(self, results, floor_seed=None):
        width = STAGE_WIDTH
        gutter = width * .03
        gap = 2.5
        pitch = (width - 2 * gutter + gap) / CARD_COUNT
        positions = []
        keys = []
        for i, card in enumerate(results):
            left, right = round(gutter + pitch * i), round(gutter + pitch * (i + 1) - gap)
            positions.append((left, right, card.rarity))
            path = Path(card.art).resolve(strict=True)
            stat = path.stat()
            keys.append((path, card.layout, card.rarity, right - left, card.height_cm, stat.st_mtime_ns, stat.st_size))

        if self.gpu_worker and self.gpu is None:
            self.gpu = self.gpu_worker.submit(self._create_gpu)
        gpu_draw = self._draw_gpu if self.gpu_worker else None
        noise = None
        if gpu_draw is None:
            noise = self.workers.submit(stage_noise, width, floor_seed)

        # Resolve repeated cards once, retaining draw order for reflections and NEW.
        jobs = {key: self.workers.submit(self.prepare, *key) for key in dict.fromkeys(keys)}
        materials = [jobs[key].result() for key in keys]
        panels = [(*position, figure) for position, (_, figure) in zip(positions, materials)]

        backing = None
        if gpu_draw and self.screen_light:
            backing = np.empty((HEIGHT * OUTPUT_SCALE, width * OUTPUT_SCALE, 4), dtype=np.uint8)
            info = skia.ImageInfo.MakeN32Premul(width * OUTPUT_SCALE, HEIGHT * OUTPUT_SCALE)
            surface = skia.Surface.MakeRasterDirect(info, backing)
        else:
            surface = skia.Surface(width * OUTPUT_SCALE, HEIGHT * OUTPUT_SCALE)
        canvas = surface.getCanvas()
        canvas.scale(OUTPUT_SCALE, OUTPUT_SCALE)
        canvas.clear(skia.ColorBLACK)
        for left, right, rarity, _ in panels:
            if rarity in ("SP", "UR"):
                glow = "ff6a3544" if rarity == "SP" else "52e2ba44"
                canvas.drawRect(skia.Rect.MakeLTRB(left, 0, right, SCREEN_BOTTOM), skia.Paint(
                    Color=color(glow), ImageFilter=skia.ImageFilters.Blur(5, 5),
                ))
        for (left, right, _, _), (screen, _) in zip(panels, materials):
            canvas.drawImageRect(screen, skia.Rect.MakeLTRB(left, 0, right, SCREEN_BOTTOM))

        if self.screen_light:
            draw_screen_light(surface, width, gpu_draw, backing)
        # Capture only the reflected rows at native render density, before
        # foreground figures and badges are painted over the screens.
        height = HEIGHT - SCREEN_BOTTOM
        strip = surface.makeImageSnapshot(skia.IRect.MakeLTRB(
            0, (SCREEN_BOTTOM - height) * OUTPUT_SCALE, width * OUTPUT_SCALE, SCREEN_BOTTOM * OUTPUT_SCALE,
        ))
        draw_stage_floor(
            canvas, strip, width, panels, noise.result() if noise else None,
            gpu_draw=gpu_draw, seed=floor_seed,
        )
        for (left, right, _, figure), card in zip(panels, results):
            panel_width = right - left
            canvas.save()
            canvas.translate(left, 0)
            if figure is not None:
                rect = figure_rect(panel_width, figure, SCREEN_BOTTOM + FOOT_DEPTH)
                draw_contact(canvas, rect, figure)
                canvas.drawImageRect(figure, rect, CUBIC)
            if card.is_new:
                w, h = self.badge.width() / 3, self.badge.height() / 3
                dest = skia.Rect.MakeXYWH((panel_width - w) / 2, SCREEN_BOTTOM - 96 - h / 2, w, h)
                canvas.drawImageRect(self.badge, dest, CUBIC)
            canvas.restore()

        # Draw after the foreground so even wide silhouettes leave the small print readable.
        for position, ((left, right, rank, _), card) in enumerate(zip(panels, results), 1):
            label = self.microtext if card.microtext is None else card.microtext
            draw_microtext(canvas, left, right, SCREEN_BOTTOM, label, self.face, position, rank)

        shade_stage_edges(canvas, width, gutter)
        credit = template_credit()
        canvas.drawImageRect(credit, skia.Rect.MakeXYWH(
            width - gutter - credit.width() / OUTPUT_SCALE, HEIGHT - 25,
            credit.width() / OUTPUT_SCALE, credit.height() / OUTPUT_SCALE,
        ), CUBIC)
        pixels = surface.makeImageSnapshot().toarray(colorType=RGBA)
        if pixels.shape[1] != self.width:
            output_height = round(HEIGHT * self.width / STAGE_WIDTH)
            pixels = cv2.resize(pixels, (self.width, output_height), interpolation=cv2.INTER_LANCZOS4)
        return encode_settlement_png(pixels, self.workers)

    def png(self, cards: Sequence[Card], *, floor_seed: int | None = None) -> bytes:
        """Render the cards in order. A fixed nonnegative seed stabilizes the floor."""
        results = tuple(cards)
        if len(results) != CARD_COUNT:
            raise ValueError("Renderer accepts exactly 10 cards")
        if floor_seed is not None and (type(floor_seed) is not int or floor_seed < 0):
            raise ValueError("floor_seed must be a nonnegative integer")
        with self.lock:
            if self.closed:
                raise RuntimeError("Renderer is closed")
            return self._png(results, floor_seed)

    def close(self):
        with self.lock:
            if self.closed:
                return
            self.closed = True
            self.workers.shutdown()
            self._stop_gpu()
            self.prepare.cache_clear()
