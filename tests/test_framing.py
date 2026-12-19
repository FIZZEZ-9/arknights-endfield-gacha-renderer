from unittest import TestCase
from unittest.mock import patch

from PIL import Image

from pull_stage.framing import analyze_art, estimate_standing_height_cm, frame_standing_figure, screen_portrait


class FramingTests(TestCase):
    def test_missed_face_retries_on_a_tighter_crop_without_shifting_coordinates(self):
        art = Image.new("RGBA", (502, 1002))
        art.paste("red", (1, 1, 501, 1001))
        face = (310, 180, 130)
        with patch("pull_stage.framing.find_face", side_effect=[None, None, face]) as detect:
            _, anchor, full_body = analyze_art(art, "full")
        self.assertTrue(full_body)
        self.assertEqual(anchor, face)
        self.assertEqual(detect.call_args.args[0].size, (500, 420))

    def test_height_changes_face_size_and_eye_line_but_keeps_horizontal_center(self):
        art = Image.new("RGBA", (300, 800))
        # Keep the marker inside the panel even when the full face fills its width.
        art.paste("red", (170, 145, 230, 155))

        def bounds(cm):
            width = 150
            bust, _ = screen_portrait(art, (200, 150, 100), True, width, height_cm=cm)
            left, top, right, bottom = bust.getbbox()
            self.assertAlmostEqual((left + right) / 2, width / 2, delta=1)
            return right - left, (top + bottom) / 2

        short, normal, tall = bounds(75), bounds(120), bounds(136)
        self.assertLess(short[0], normal[0])
        self.assertLess(normal[0], tall[0])
        self.assertGreater(short[1], normal[1])
        self.assertGreater(normal[1], tall[1])
        self.assertEqual(short, bounds(80))

    def test_standing_height_estimate_is_bounded_and_tapers(self):
        estimate = estimate_standing_height_cm
        self.assertEqual(estimate(3), 75)
        self.assertLess(estimate(4.9), estimate(5.4))
        self.assertGreater(estimate(5.4) - estimate(4.9), estimate(6.4) - estimate(5.9))
        self.assertLess(estimate(30), 140)

    def test_measured_height_takes_precedence_with_or_without_face(self):
        shadow = Image.new("RGBA", (100, 300), "black")
        face = (50, 30, 50)
        with patch("pull_stage.framing.estimate_standing_height_cm", return_value=120) as estimate:
            short = frame_standing_figure(shadow, face, 150, 1, height_cm=90)
            tall = frame_standing_figure(shadow, face, 150, 1, height_cm=132)
            no_face = frame_standing_figure(shadow, None, 150, 1, height_cm=90)
            estimate.assert_not_called()
            automatic = frame_standing_figure(shadow, face, 150, 1)
            estimate.assert_called_once()

        self.assertEqual(short.height, 178)
        self.assertEqual(no_face.height, 194)
        self.assertEqual(automatic.height, 238)
        self.assertEqual(tall.height, 262)

    def test_wide_accessories_keep_body_scale_with_limited_bleed(self):
        narrow = Image.new("RGBA", (100, 300))
        narrow.paste("black", (20, 0, 80, 300))
        wide = Image.new("RGBA", (300, 300))
        wide.paste(narrow, (100, 0))
        wide.paste("black", (0, 120, 300, 160))

        narrow = frame_standing_figure(narrow, (50, 45, 42), 150, 2)
        wide = frame_standing_figure(wide, (150, 45, 42), 150, 2)
        self.assertEqual(wide.height, narrow.height)
        self.assertEqual(wide.width, 384)
        self.assertEqual(wide.getpixel((0, wide.height // 2))[3], 0)
        self.assertEqual(wide.getpixel((wide.width // 2, wide.height - 1))[3], 255)

    def test_wide_standing_figure_without_detected_face(self):
        image = Image.new("RGBA", (250, 330))
        image.paste("red", (90, 10, 160, 310))
        image.paste("red", (5, 130, 245, 220))
        with patch("pull_stage.framing.find_face", return_value=None):
            self.assertTrue(analyze_art(image, "auto")[2])
            self.assertFalse(analyze_art(image, "portrait")[2])

    def test_wide_full_body_and_explicit_portrait(self):
        image = Image.new("RGBA", (280, 320))
        image.paste((180, 120, 120, 255), (20, 10, 260, 310))
        face = (145, 50, 35)
        with patch("pull_stage.framing.find_face", return_value=face):
            subject, anchor, full_body = analyze_art(image, "auto")
            self.assertEqual(subject.size, (240, 300))
            self.assertEqual(anchor, face)
            self.assertTrue(full_body)
            self.assertFalse(analyze_art(image, "portrait")[2])

    def test_wide_half_body_stays_portrait_in_auto(self):
        image = Image.new("RGBA", (280, 320))
        image.paste((180, 120, 120, 255), (20, 10, 260, 310))
        with patch("pull_stage.framing.find_face", return_value=(120, 95, 90)):
            self.assertFalse(analyze_art(image, "auto")[2])

    def test_off_center_face_moves_to_screen_center_and_eye_line(self):
        image = Image.new("RGBA", (240, 380))
        image.paste("red", (161, 59, 170, 68))
        face = (165.5, 63.5, 80)
        framed, aligned = screen_portrait(image, face, True, 147)
        self.assertTrue(aligned)
        self.assertEqual(framed.size, (147, 559))
        self.assertEqual(framed.getpixel((73, 200)), (255, 0, 0, 255))
        self.assertFalse(screen_portrait(image, None, True, 147)[1])
