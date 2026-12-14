"""Tests for camera frame normalization."""

from __future__ import annotations

import unittest

import numpy as np

from gesturechess.vision.camera import crop_black_borders, fit_frame_to_size


class BorderCropTests(unittest.TestCase):
    def test_uniform_black_border_is_removed(self) -> None:
        frame = np.zeros((200, 200, 3), dtype=np.uint8)
        frame[20:180, 20:180] = 180

        result = crop_black_borders(frame)

        self.assertEqual(result.shape, (160, 160, 3))

    def test_frame_without_border_is_unchanged(self) -> None:
        frame = np.full((200, 200, 3), 120, dtype=np.uint8)
        result = crop_black_borders(frame)
        self.assertEqual(result.shape, frame.shape)

    def test_all_black_frame_is_not_cropped_to_nothing(self) -> None:
        frame = np.zeros((120, 160, 3), dtype=np.uint8)
        result = crop_black_borders(frame)
        self.assertEqual(result.shape, frame.shape)

    def test_dark_edges_with_a_bright_detail_are_kept(self) -> None:
        frame = np.full((200, 200, 3), 4, dtype=np.uint8)
        frame[0, 0] = 255
        frame[100:120, 100:120] = 200

        result = crop_black_borders(frame)

        self.assertEqual(result.shape, frame.shape)


class FitFrameTests(unittest.TestCase):
    def test_wide_frame_is_center_cropped_not_stretched(self) -> None:
        frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        frame[:, :160] = (255, 0, 0)      # blue pillarbox
        frame[:, 160:1120] = (220, 220, 220)
        frame[:, 1120:] = (0, 0, 255)     # red pillarbox

        result = fit_frame_to_size(frame, 640, 480)

        self.assertEqual(result.shape, (480, 640, 3))
        # The pillarbox colours must be cropped away, not squeezed into view.
        self.assertGreater(int(result[:, :8].min()), 180)
        self.assertGreater(int(result[:, -8:].min()), 180)

    def test_tall_frame_is_center_cropped(self) -> None:
        frame = np.zeros((640, 480, 3), dtype=np.uint8)
        frame[:80] = (255, 0, 0)
        frame[80:560] = (200, 200, 200)
        frame[560:] = (0, 0, 255)

        result = fit_frame_to_size(frame, 640, 480)

        self.assertEqual(result.shape, (480, 640, 3))
        self.assertGreater(int(result[:6].min()), 150)
        self.assertGreater(int(result[-6:].min()), 150)

    def test_already_correct_size_is_unchanged(self) -> None:
        frame = np.full((480, 640, 3), 123, dtype=np.uint8)
        result = fit_frame_to_size(frame, 640, 480)
        self.assertEqual(result.shape, (480, 640, 3))
        self.assertTrue(np.all(result == 123))

    def test_empty_frame_is_returned(self) -> None:
        frame = np.zeros((0, 0, 3), dtype=np.uint8)
        result = fit_frame_to_size(frame, 640, 480)
        self.assertEqual(result.shape, (0, 0, 3))


if __name__ == "__main__":
    unittest.main()
