from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import numpy as np
from PIL import Image

from pull_stage import Card, Renderer
from pull_stage.__main__ import load_cards


class StageTests(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.art = self.root / "立绘.png"
        art = Image.new("RGBA", (120, 320))
        art.paste("#98bbff", (20, 10, 100, 310))
        art.save(self.art)
        self.manifest = self.root / "cards.json"

    def test_only_ten_cards_are_accepted(self):
        with Renderer() as renderer:
            for n in (0, 1, 5, 9, 11):
                with self.subTest(n=n):
                    with self.assertRaisesRegex(ValueError, "exactly 10"):
                        renderer.png([Card("missing.png", "R")] * n)
                    self.manifest.write_text(json.dumps([{}] * n))
                    with self.assertRaisesRegex(ValueError, "exactly 10"):
                        load_cards(self.manifest)

    def test_invalid_card(self):
        for values in ({"layout": "bad"}, {"height_cm": float("nan")}, {"is_new": 1}):
            with self.assertRaises(ValueError):
                Card(self.art, "R", **values)
        with self.assertRaises(ValueError):
            Card(self.art, "unknown")

    def test_render_cached_full_bodies_and_portraits(self):
        rows = [dict(art=self.art.name, rarity=r, layout="full", is_new=i == 0)
                for i, r in enumerate(["R", "SR", "SSR", "SP", "UR"] * 2)]
        rows[3]["layout"] = "portrait"
        self.manifest.write_text(json.dumps(rows))
        cards = load_cards(self.manifest)
        self.assertEqual(cards[0].art, self.art)
        cache = self.root / "cache"
        with Renderer(cache_dir=cache) as renderer:
            data = renderer.png(cards, floor_seed=12)
            self.assertEqual(data, renderer.png(cards, floor_seed=12))
        with self.assertRaises(RuntimeError):
            renderer.png(cards)
        with Image.open(BytesIO(data)) as img:
            self.assertEqual((img.format, img.size, img.mode), ("PNG", (1920, 976), "RGB"))
            pixels = np.asarray(img)
        self.assertGreater(pixels[-80:].std(), 3)
        self.assertGreater(pixels[:, :, 0].std(), 10)
        self.assertTrue(list(cache.rglob("*.png")))
        with patch("pull_stage.art.analyze_framing", side_effect=AssertionError("cache miss")):
            with Renderer(cache_dir=cache) as renderer:
                self.assertEqual(data, renderer.png(cards, floor_seed=12))

    def test_gpu_failure_falls_back_to_cpu(self):
        cards = [Card(self.art, "R", "portrait")] * 10
        with patch.object(Renderer, "_create_gpu", side_effect=RuntimeError("no EGL")):
            with Renderer(gpu=True) as renderer, self.assertLogs("pull_stage.render", level="ERROR"):
                fallback = renderer.png(cards, floor_seed=1)
                self.assertIsNone(renderer.gpu_worker)
                self.assertEqual(fallback, renderer.png(cards, floor_seed=1))
