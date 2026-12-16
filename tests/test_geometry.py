"""Tests for host/geometry.py: the rectangle math, with no screen."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "host"))

import geometry  # noqa: E402


class ScreenBox(unittest.TestCase):
    def test_orders_corners(self):
        self.assertEqual(geometry.screen_box(200, 150, 100, 50), (100, 50, 100, 100))

    def test_too_small_is_none(self):
        self.assertIsNone(geometry.screen_box(0, 0, 43, 100))
        self.assertIsNone(geometry.screen_box(0, 0, 100, 43))

    def test_44_is_enough(self):
        self.assertEqual(geometry.screen_box(0, 0, 44, 44), (0, 0, 44, 44))


class Layout(unittest.TestCase):
    def test_bounds_of_two_monitors(self):
        monitors = [(0, 0, 1920, 1080), (1920, -200, 1280, 1024)]
        self.assertEqual(geometry.layout_bounds(monitors), (0, -200, 3200, 1280))

    def test_no_monitors(self):
        with self.assertRaises(ValueError):
            geometry.layout_bounds([])

    def test_scale_from_grim_width(self):
        self.assertEqual(geometry.layout_scale((0, 0, 1920, 1080), 1920, 1080), 1)
        self.assertEqual(geometry.layout_scale((0, 0, 1536, 864), 3072, 1728), 2)

    def test_second_monitor_pixels_at_scale_2(self):
        layout = (0, 0, 3200, 1080)
        box = geometry.monitor_pixels((1920, 0, 1280, 1080), layout, 2, 6400, 2160)
        self.assertEqual(box, (3840, 0, 2560, 2160))

    def test_monitor_pixels_negative_origin(self):
        layout = (0, -200, 3200, 1280)
        box = geometry.monitor_pixels((0, 0, 1920, 1080), layout, 1, 3200, 1280)
        self.assertEqual(box, (0, 200, 1920, 1080))

    def test_monitor_pixels_clipped_to_picture(self):
        box = geometry.monitor_pixels((0, 0, 2000, 1200), (0, 0, 2000, 1200), 1, 1920, 1080)
        self.assertEqual(box, (0, 0, 1920, 1080))


class WindowToPixels(unittest.TestCase):
    def test_same_size(self):
        self.assertEqual(
            geometry.window_to_pixels((10, 20, 100, 50), (1920, 1080), (1920, 1080)),
            (10, 20, 100, 50),
        )

    def test_scale_2_picture(self):
        self.assertEqual(
            geometry.window_to_pixels((10, 20, 100, 50), (1920, 1080), (3840, 2160)),
            (20, 40, 200, 100),
        )

    def test_fractional_scale(self):
        # 1.25 scale: a 1536 wide window over a 1920 wide picture.
        self.assertEqual(
            geometry.window_to_pixels((100, 100, 200, 80), (1536, 864), (1920, 1080)),
            (125, 125, 250, 100),
        )

    def test_clipped_to_picture(self):
        self.assertEqual(
            geometry.window_to_pixels((1900, 1060, 100, 100), (1920, 1080), (1920, 1080)),
            (1900, 1060, 20, 20),
        )

    def test_empty_window(self):
        with self.assertRaises(ValueError):
            geometry.window_to_pixels((0, 0, 1, 1), (0, 1080), (1920, 1080))


class ClipToScreen(unittest.TestCase):
    def test_inside(self):
        self.assertEqual(geometry.clip_to_screen(10, 10, 50, 50, 100, 100), (10, 10, 50, 50))

    def test_negative_corner(self):
        self.assertEqual(geometry.clip_to_screen(-10, -5, 50, 50, 100, 100), (0, 0, 40, 45))

    def test_past_edge(self):
        self.assertEqual(geometry.clip_to_screen(80, 90, 50, 50, 100, 100), (80, 90, 20, 10))

    def test_off_screen(self):
        with self.assertRaises(ValueError):
            geometry.clip_to_screen(200, 200, 50, 50, 100, 100)

    def test_empty(self):
        with self.assertRaises(ValueError):
            geometry.clip_to_screen(0, 0, 0, 10, 100, 100)


if __name__ == "__main__":
    unittest.main()
