"""Draw ten little survey robots from primitives, then render a reproducible sample."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw

from pull_stage import Card, Renderer


def robot(index, accent):
    art = Image.new("RGBA", (480, 960))
    d = ImageDraw.Draw(art)
    ink, steel, white = "#162337", "#657997", "#eff7ff"
    accent = "#" + accent

    def box(x, y, w, h, radius, fill, stroke=ink, line=6):
        d.rounded_rectangle((x, y, x + w, y + h), radius, fill, stroke, line)

    def disk(x, y, r, fill):
        d.ellipse((x - r, y - r, x + r, y + r), fill)

    # Antennas, boots and a jointed pressure suit.
    variant = index % 5
    for sign in (-1, 1):
        x = 240 + sign * 69
        box(x - 35, 636, 70, 248, 32, ink)
        box(x - 52, 715, 104, 133, 22, white)
        box(x - 60, 835, 120, 72, 22, accent)
        box(x - 60, 889, 120, 26, 9, ink)
        x = 240 + sign * 146
        box(x - 35, 432, 70, 208, 35, steel)
        box(x - 42, 503, 84, 105, 28, white)
        disk(x, 622, 35, ink)
        if variant in (1, 4):
            d.polygon([(x - 50, 210), (x, 28), (x + 50, 210)], ink)
            d.polygon([(x - 35, 200), (x, 60), (x + 35, 200)], accent)
    if variant in (0, 2, 4):
        d.line((240, 145, 240, 40), ink, 14)
        disk(240, 40, 30, ink)
        disk(240, 40, 21, accent)
    box(128, 392, 224, 290, 66, white)
    box(142, 568, 196, 84, 24, steel)
    box(171, 587, 138, 46, 12, ink)
    for x in range(191, 301, 30):
        box(x, 600, 17, 20, 4, accent, None)
    d.polygon([(188, 396), (45, 545), (119, 528), (74, 655), (230, 436)], accent)
    box(102, 375, 276, 85, 35, accent)
    box(122, 455, 236, 32, 15, accent)
    # Ceramic shell, asymmetric reflections and a recessed faceplate.
    for x in (55, 425):
        box(x - 33, 204, 66, 157, 27, accent)
    box(48, 87, 384, 320, 90 if variant != 3 else 150, white, ink, 10)
    box(75, 168, 330, 203, 77, ink)
    box(89, 181, 302, 164, 64, "#263950", None)
    d.arc((105, 197, 370, 318), 193, 268, "#55738e", 8)
    for x in (196, 284):
        if index in (1, 5, 8):
            d.arc((x - 21, 240, x + 21, 307), 182, 358, accent, 15)
        else:
            box(x - 17, 234, 34, 68, 16, accent, None)
            disk(x - 4, 249, 6, white)
    box(199, 112, 82, 22, 11, accent, None)
    d.arc((218, 291, 262, 319), 5, 175, white, 5)
    for x in (130, 350):
        for k in (-12, 0, 12):
            d.line((x + k, 301, x + k - 5, 313), "#fb9b91", 5)
    return art


def generate(folder: Path):
    folder.mkdir(exist_ok=True, parents=True)
    palette = "61cbff d790ff 60efd5 ffb244 ff805e b4f552 70cbff ff99bf 98abff ffc454".split()
    ranks = "R SR R SSR SP UR R SR R SSR".split()
    rows = []
    for index, (accent, rarity) in enumerate(zip(palette, ranks)):
        name = f"rover-{index}.png"
        robot(index, accent).save(folder / name)
        rows.append(dict(art=name, rarity=rarity, layout="full", is_new=index in (4, 9),
                         height_cm=104 + (index * 11) % 31))
    (folder / "cards.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    return [Card(**{**row, "art": folder / row["art"]}) for row in rows]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep", type=Path, help="Also save the input images and cards.json here")
    parser.add_argument("-o", type=Path, default=Path("preview.png"))
    args = parser.parse_args()
    with TemporaryDirectory() as tmp, Renderer() as renderer:
        cards = generate(args.keep or Path(tmp))
        args.o.write_bytes(renderer.png(cards, floor_seed=42))
