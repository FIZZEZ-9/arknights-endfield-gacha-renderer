from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import numpy as np
from PIL import Image

from pull_stage import Card, Renderer
from pull_stage.render import RGBA
from pull_stage.__main__ import load_manifest, main
from pull_stage.customize import output_width
from pull_stage.demo import generate


class CustomizationTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.art = self.root / "test.png"
        Image.new("RGB", (80, 120), "#273352").save(self.art)
        self.cards = [Card(self.art, "SR", is_new=True)] * 10

    def test_presets_and_invalid_sizes(self):
        self.assertEqual([output_width(n) for n in ("1K", "2k", "3k", "4K")], [1920, 2560, 3072, 3840])
        self.assertEqual(output_width(scale=.5), 960)
        self.assertEqual(output_width("2048"), 2048)
        for value in (0, 319, 4097, "8K", True, 1.5):
            with self.assertRaises(ValueError):
                output_width(value)
        with self.assertRaises(ValueError):
            output_width("2k", 1.5)
        for factor in (0, -1, float("inf"), float("nan"), 3):
            with self.assertRaises(ValueError):
                output_width(scale=factor)

    def test_4k_dimensions(self):
        with Renderer(resolution="4k") as renderer:
            with Image.open(BytesIO(renderer.png(self.cards, floor_seed=1))) as result:
                self.assertEqual(result.size, (3840, 1951))

    def test_demo_is_non_destructive_and_cli_overrides_config(self):
        manifest = generate(self.root / "sample")
        with self.assertRaises(ValueError):
            generate(manifest.parent)
        cards, options = load_manifest(manifest)
        self.assertEqual(len(cards), 10)
        self.assertEqual(options["resolution"], "1k")
        data = json.loads(manifest.read_text(encoding="utf8"))
        data["scale"] = .5
        del data["resolution"]
        data["cards"][0]["microtext"] = ""
        manifest.write_text(json.dumps(data), encoding="utf8")
        with patch("sys.argv", ["pull-stage", str(manifest), "--width", "1024", "--microtext", "NO {index}"]):
            main()
        with Image.open(manifest.with_name("result.png")) as result:
            self.assertEqual(result.size, (1024, 520))

    def test_demo_contains_only_clean_rgba_illustrations(self):
        cards, _ = load_manifest(generate(self.root / "demo"))
        self.assertEqual(len({card.art for card in cards}), 10)
        unique = {card.art.read_bytes() for card in cards}
        self.assertEqual(len(unique), 8)
        for data in unique:
            offset = 8
            chunks = set()
            while offset < len(data):
                chunks.add(data[offset + 4:offset + 8])
                offset += int.from_bytes(data[offset:offset + 4], "big") + 12
            self.assertEqual(offset, len(data))
            self.assertEqual(chunks, {b"IHDR", b"IDAT", b"IEND"})
            with Image.open(BytesIO(data)) as art:
                self.assertEqual(art.mode, "RGBA")
                rgba = np.asarray(art)
                self.assertEqual(art.getchannel("A").getextrema(), (0, 255))
                self.assertFalse(rgba[rgba[:, :, 3] == 0].any())

    def test_custom_icons_are_local_and_text_does_not_leak_between_duplicates(self):
        for name, color in [("star.png", "#ff0000"), ("star-SR.png", "#00ff00"), ("new.png", "#0000ff")]:
            Image.new("RGBA", (30, 30), color).save(self.root / name)
        with Renderer(assets_dir=self.root, microtext="", screen_light=False) as renderer:
            self.assertEqual(tuple(renderer.strips["R"].toarray(colorType=RGBA)[22, 22, :3]), (255, 0, 0))
            self.assertEqual(tuple(renderer.strips["SR"].toarray(colorType=RGBA)[22, 22, :3]), (0, 255, 0))
            self.assertEqual(tuple(renderer.badge.toarray(colorType=RGBA)[60, 135, :3]), (0, 0, 255))
            original = renderer.png(self.cards, floor_seed=3)
            rendered = np.asarray(Image.open(BytesIO(original)))
            self.assertTupleEqual(tuple(rendered[720, 145]), (0, 0, 255))
            self.assertTupleEqual(tuple(rendered[790, 132]), (0, 255, 0))
            altered = self.cards.copy()
            altered[0] = Card(self.art, "SR", is_new=True, microtext="SLOT {index}\n{rarity}")
            custom = renderer.png(altered, floor_seed=3)
            delta = np.any(np.asarray(Image.open(BytesIO(original))) != np.asarray(Image.open(BytesIO(custom))), axis=2)
            self.assertTrue(delta[800:836, 58:240].any())
            # Neighboring screens stay independent. Reflected light can spread across the floor.
            self.assertFalse(delta[:834, 250:].any())
            self.assertTrue(delta[838:, 58:240].any())
        with Renderer() as renderer:
            self.assertFalse(np.array_equal(renderer.strips["SR"].toarray(colorType=RGBA)[22, 22, :3], [0, 255, 0]))

    def test_silhouette_occludes_both_lines_of_screen_text(self):
        # The opaque center of this cutout covers only part of a long label.
        art = Image.new("RGBA", (100, 320))
        art.paste("#abcfeb", (30, 10, 70, 310))
        art.save(self.art)
        cards = [Card(self.art, "R", layout="full")] * 10
        with Renderer(microtext="", screen_light=False) as renderer:
            blank = renderer.png(cards, floor_seed=12)
            label = "M" * 32 + "\n" + "M" * 48
            cards[0] = Card(self.art, "R", layout="full", microtext=label)
            labeled = renderer.png(cards, floor_seed=12)
        delta = np.any(np.asarray(Image.open(BytesIO(blank))) != np.asarray(Image.open(BytesIO(labeled))), axis=2)
        for line in (delta[807:820], delta[822:832]):
            self.assertTrue(line[:, 78:115].any())
            self.assertFalse(line[:, 135:158].any())

    def test_bad_assets_and_text(self):
        with self.assertRaises(ValueError):
            Card(self.art, "SR", microtext="1\n2\n3")
        with self.assertRaises(ValueError):
            Renderer(microtext="!" * 81)
        Image.new("RGBA", (10, 10)).save(self.root / "star.png")
        with self.assertRaisesRegex(ValueError, "transparent"):
            Renderer(assets_dir=self.root)
