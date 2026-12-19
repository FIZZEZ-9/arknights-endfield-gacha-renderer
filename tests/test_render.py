from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from unittest import TestCase
from unittest.mock import patch

import numpy as np
from PIL import Image

from pull_stage import render


class SettlementPngTest(TestCase):
    def test_rgb_round_trip_with_and_without_acceleration(self):
        # Primary colors catch channel swaps. A decreasing channel exercises Up wraparound.
        pixels = np.array([
            [[255, 0, 0, 255], [0, 255, 0, 255], [0, 0, 255, 255]],
            [[0, 0, 255, 255], [255, 0, 0, 255], [0, 255, 0, 255]],
        ], dtype=np.uint8)
        for encoder in (render.isal_zlib, None):
            with self.subTest(encoder=encoder), patch.object(render, 'isal_zlib', encoder):
                data = render.encode_settlement_png(pixels)
                with Image.open(BytesIO(data)) as image:
                    self.assertEqual(image.format, 'PNG')
                    image.verify()
                with Image.open(BytesIO(data)) as image:
                    np.testing.assert_array_equal(np.asarray(image), pixels[:, :, :3])

    def test_near_lossless_settlement_across_row_blocks(self):
        # Cover every channel value and uneven block boundaries, including 254/255.
        pixels = np.arange(7 * 257 * 4, dtype=np.uint16).reshape(7, 257, 4).astype(np.uint8)
        pixels[:, :, 2] = np.arange(257).astype(np.uint8)
        pixels[:, :, 3] = 255
        original = pixels.copy()
        rgb = pixels[:, :, :3].astype(np.int16)
        expected = np.rint(rgb / 3) * 3
        with ThreadPoolExecutor(max_workers=3) as workers:
            for encoder in (render.isal_zlib, None):
                with self.subTest(encoder=encoder), patch.object(render, 'isal_zlib', encoder):
                    data = render.encode_settlement_png(pixels, workers)
                    with Image.open(BytesIO(data)) as image:
                        decoded = np.asarray(image)
                        np.testing.assert_array_equal(decoded, expected)
                        self.assertLessEqual(np.max(np.abs(decoded - rgb)), 1)
        np.testing.assert_array_equal(pixels, original)
