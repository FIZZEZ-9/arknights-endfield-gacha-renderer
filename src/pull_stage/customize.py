"""Output sizing and optional, locally supplied decorations."""

from math import isfinite
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps
import numpy as np
import skia


PRESETS = {"1k": 1920, "2k": 2560, "3k": 3072, "4k": 3840}
DEFAULT_MICROTEXT = "PULL STAGE\nNO. {index}   /   {rarity}"


def output_width(resolution=None, scale=None) -> int:
    if scale is not None:
        if resolution is not None:
            raise ValueError("Choose either resolution or scale")
        if type(scale) not in (float, int) or not 0 < scale <= 4096 / 1920 or not isfinite(scale):
            raise ValueError("Invalid output scale")
        resolution = round(1920 * scale)
    if resolution is None:
        return 1920
    if isinstance(resolution, str):
        key = resolution.strip().lower()
        resolution = int(key) if key.isdecimal() else PRESETS.get(key)
    if type(resolution) is not int or not 320 <= resolution <= 4096:
        raise ValueError("Use 1K, 2K, 3K, 4K or an integer width from 320 to 4096")
    return resolution


def check_text(text):
    if not isinstance(text, str) or text.count("\n") > 1 or any(len(row) > 80 for row in text.split("\n")):
        raise ValueError("microtext accepts up to two lines of 80 characters each")


def read_icon(path: Path, size: tuple[int, int]):
    """Fit a custom mark without distorting the illustration."""
    if not path.exists():
        return None
    with Image.open(path, formats=["PNG"]) as source:
        if max(source.size) > 2048 or getattr(source, "is_animated", False):
            raise ValueError(f"{path} must be a still PNG no larger than 2048 × 2048")
        icon = source.convert("RGBA")
    if not icon.getchannel("A").getbbox():
        raise ValueError(f"{path} is completely transparent")
    return ImageOps.pad(icon, size, method=Image.Resampling.LANCZOS, color=(0, 0, 0, 0))


def read_font(path: Path):
    if not path.exists():
        return None
    face = skia.Typeface.MakeFromData(skia.Data.MakeWithCopy(path.read_bytes()))
    if face is None:
        raise ValueError(f"Cannot load font {path}")
    return face


def line_font(text, face, size):
    if face is None:
        manager = skia.FontMgr.RefDefault()
        sample = next((c for c in text if not c.isascii()), "A")
        face = manager.matchFamilyStyleCharacter("", skia.FontStyle.Bold(), ["zh-Hans"], ord(sample))
    if face is None and text.isascii():
        return None
    if face is None or any(not face.unicharToGlyph(ord(c)) for c in text if not c.isspace()):
        raise ValueError("Missing microtext glyphs. Install a suitable font or supply assets/font.ttf")
    font = skia.Font(face, size)
    font.setSubpixel(True)
    font.setHinting(skia.FontHinting.kNone)
    return font


def draw_microtext(canvas, left, right, bottom, text, face, index, rarity):
    text = text.replace("{index}", f"{index:02}").replace("{rarity}", rarity)
    center = (left + right) / 2
    width = (right - left) * .86
    for row, label in enumerate(text.split("\n")):
        if not label.strip():
            continue
        font = line_font(label, face, 7.8 if row == 0 else 6.6)
        if font is None:
            # Minimal Linux containers may have no installed system fonts.
            fallback = ImageFont.load_default(size=16 if row == 0 else 13)
            bounds = fallback.getbbox(label, stroke_width=1)
            layer = Image.new("RGBA", (bounds[2] - bounds[0], bounds[3] - bounds[1]))
            ImageDraw.Draw(layer).text((-bounds[0], -bounds[1]), label, font=fallback, fill="white",
                                       stroke_width=1, stroke_fill="#00000070")
            stamp = skia.Image.fromarray(np.asarray(layer), colorType=skia.ColorType.kRGBA_8888_ColorType)
            w, h = min(width, stamp.width() / 2), stamp.height() / 2
            box = skia.Rect.MakeXYWH(center - w / 2, bottom - (18 if row == 0 else 6) - h / 2, w, h)
            canvas.drawImageRect(stamp, box, skia.SamplingOptions(skia.FilterMode.kLinear))
            continue
        length = font.measureText(label)
        if length <= 0:
            continue
        canvas.save()
        canvas.translate(center, bottom - (15 if row == 0 else 4))
        canvas.scale(min(1, width / length), 1)
        outline = skia.Paint(Color=skia.ColorBLACK, Alphaf=.45, AntiAlias=True,
                             Style=skia.Paint.kStroke_Style, StrokeWidth=1.2, StrokeJoin=skia.Paint.kRound_Join)
        canvas.drawString(label, -length / 2, 0, font, outline)
        paint = skia.Paint(Color=skia.ColorWHITE, Alphaf=.91 if row == 0 else .82, AntiAlias=True)
        canvas.drawString(label, -length / 2, 0, font, paint)
        canvas.restore()
