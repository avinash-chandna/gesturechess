"""Tests for hand-shape classification and stabilization.

The hand landmarks are synthetic, so these tests run quickly without a camera.
"""

import unittest

from gesturechess.vision.gesture_detector import (
    CursorSmoother,
    Gesture,
    GestureDetector,
)


def make_hand(mode: str):
    """Build 21 MediaPipe-style landmarks for a hand pose.

    Coordinates are normalized image coordinates with y increasing downward.
    """
    points = [(0.5, 0.9, 0.0) for _ in range(21)]

    # Palm and wrist.
    points[0] = (0.50, 0.90, 0.0)
    points[1] = (0.41, 0.80, 0.0)
    points[2] = (0.37, 0.74, 0.0)
    points[3] = (0.33, 0.68, 0.0)
    points[4] = (0.28, 0.63, 0.0)

    points[5] = (0.48, 0.68, 0.0)
    points[6] = (0.48, 0.55, 0.0)
    points[7] = (0.48, 0.46, 0.0)
    points[8] = (0.48, 0.36, 0.0)

    points[9] = (0.52, 0.68, 0.0)
    points[10] = (0.52, 0.54, 0.0)
    points[11] = (0.52, 0.44, 0.0)
    points[12] = (0.52, 0.34, 0.0)

    points[13] = (0.56, 0.69, 0.0)
    points[14] = (0.57, 0.56, 0.0)
    points[15] = (0.57, 0.46, 0.0)
    points[16] = (0.57, 0.36, 0.0)

    points[17] = (0.60, 0.72, 0.0)
    points[18] = (0.62, 0.60, 0.0)
    points[19] = (0.63, 0.52, 0.0)
    points[20] = (0.63, 0.43, 0.0)

    if mode in {"point", "pinch"}:
        for base in (9, 13, 17):
            points[base + 1] = (points[base][0], 0.61, 0.0)
            points[base + 2] = (points[base][0], 0.65, 0.0)
            points[base + 3] = (points[base][0], 0.72, 0.0)

    if mode == "fist":
        curled = {
            5: (0.48, 0.68),
            6: (0.49, 0.62),
            8: (0.49, 0.75),
            9: (0.52, 0.68),
            10: (0.53, 0.62),
            12: (0.53, 0.74),
            13: (0.56, 0.69),
            14: (0.57, 0.63),
            16: (0.57, 0.75),
            17: (0.60, 0.72),
            18: (0.61, 0.67),
            20: (0.61, 0.77),
        }
        for index, (x, y) in curled.items():
            points[index] = (x, y, 0.0)
        points[4] = (0.46, 0.73, 0.0)

    if mode == "pinch":
        points[4] = (0.49, 0.37, 0.0)
        points[3] = (0.42, 0.51, 0.0)
        points[2] = (0.39, 0.64, 0.0)

    return points


def feed(detector, mode, frames=4, start=0.0, step=1 / 30):
    """Feed identical hand frames and return the last reading."""
    reading = None
    for index in range(frames):
        reading = detector.update(
            make_hand(mode), handedness="Right", now=start + index * step
        )
    return reading


class GestureDetectorTests(unittest.TestCase):
    def test_pointing(self):
        detector = GestureDetector(stable_frames=3)
        reading = feed(detector, "point")
        self.assertEqual(reading.gesture, Gesture.POINT)
        self.assertEqual(reading.raw_gesture, Gesture.POINT)
        self.assertIsNotNone(reading.pointer)

    def test_open_palm(self):
        detector = GestureDetector(stable_frames=3)
        reading = feed(detector, "open_palm", frames=3)
        self.assertEqual(reading.gesture, Gesture.OPEN_PALM)
        self.assertEqual(reading.event, Gesture.OPEN_PALM)

    def test_fist(self):
        detector = GestureDetector(stable_frames=3)
        reading = feed(detector, "fist", frames=3)
        self.assertEqual(reading.raw_gesture, Gesture.FIST)
        self.assertEqual(reading.gesture, Gesture.FIST)
        self.assertEqual(reading.event, Gesture.FIST)

    def test_pinch_event_fires_once_per_pinch(self):
        detector = GestureDetector(stable_frames=3, cooldown_seconds=0.1)
        # First two frames are not yet stable, third emits a pinch.
        first = detector.update(make_hand("pinch"), now=0.0)
        second = detector.update(make_hand("pinch"), now=1 / 30)
        third = detector.update(make_hand("pinch"), now=2 / 30)
        fourth = detector.update(make_hand("pinch"), now=3 / 30)
        self.assertIsNone(first.event)
        self.assertIsNone(second.event)
        self.assertEqual(third.event, Gesture.PINCH)
        self.assertEqual(third.gesture, Gesture.PINCH)
        self.assertIsNone(fourth.event)
        self.assertEqual(fourth.event_id, third.event_id)

    def test_release_and_second_pinch(self):
        detector = GestureDetector(stable_frames=3, cooldown_seconds=0.1)
        feed(detector, "pinch", frames=4, start=0.0)
        # Open palm releases the pinch and becomes the stable gesture.
        reading = feed(detector, "open_palm", frames=3, start=0.2)
        self.assertEqual(reading.raw_gesture, Gesture.OPEN_PALM)
        self.assertEqual(reading.gesture, Gesture.OPEN_PALM)

        reading = feed(detector, "pinch", frames=3, start=0.5)
        self.assertEqual(reading.event, Gesture.PINCH)

    def test_pinch_cooldown_blocks_rapid_second_click(self):
        detector = GestureDetector(stable_frames=3, cooldown_seconds=0.5)
        feed(detector, "pinch", frames=3, start=0.0)
        feed(detector, "open_palm", frames=3, start=0.2)
        reading = feed(detector, "pinch", frames=3, start=0.3)
        self.assertEqual(reading.gesture, Gesture.PINCH)
        self.assertIsNone(reading.event)

        feed(detector, "open_palm", frames=3, start=0.7)
        reading = feed(detector, "pinch", frames=3, start=0.8)
        self.assertEqual(reading.event, Gesture.PINCH)

    def test_hand_lost_resets_state(self):
        detector = GestureDetector(stable_frames=3)
        feed(detector, "pinch")
        lost = detector.hand_lost()
        self.assertEqual(lost.gesture, Gesture.NONE)
        self.assertIsNone(lost.pointer)
        self.assertEqual(detector.stable_gesture, Gesture.NONE)

        # Pinching again after reacquisition requires stabilization.
        reading = detector.update(make_hand("pinch"), now=1.0)
        self.assertIsNone(reading.event)
        self.assertNotEqual(reading.gesture, Gesture.PINCH)

    def test_short_landmark_list_is_ignored(self):
        detector = GestureDetector()
        reading = detector.update([(0.5, 0.5, 0.0)] * 5)
        self.assertEqual(reading.gesture, Gesture.NONE)

    def test_pointer_is_average_of_pinch_tips(self):
        detector = GestureDetector(stable_frames=1)
        reading = detector.update(make_hand("pinch"), now=0.0)
        thumb = make_hand("pinch")[4]
        index = make_hand("pinch")[8]
        self.assertAlmostEqual(reading.pointer[0], (thumb[0] + index[0]) / 2)
        self.assertAlmostEqual(reading.pointer[1], (thumb[1] + index[1]) / 2)


class CursorSmootherTests(unittest.TestCase):
    def test_first_point_is_immediate(self):
        smoother = CursorSmoother(smoothing=0.3)
        self.assertEqual(smoother.update((0.2, 0.4)), (0.2, 0.4))

    def test_smoothing_moves_towards_new_point(self):
        smoother = CursorSmoother(smoothing=0.3, snap_distance=0.9)
        smoother.update((0.2, 0.2))
        result = smoother.update((0.4, 0.2), dt=1 / 30)
        self.assertGreater(result[0], 0.2)
        self.assertLess(result[0], 0.4)
        self.assertAlmostEqual(result[1], 0.2)

    def test_large_jump_snaps(self):
        smoother = CursorSmoother(smoothing=0.3, snap_distance=0.2)
        smoother.update((0.1, 0.1))
        result = smoother.update((0.8, 0.8), dt=1 / 30)
        self.assertEqual(result, (0.8, 0.8))

    def test_none_resets(self):
        smoother = CursorSmoother()
        smoother.update((0.1, 0.1))
        self.assertIsNone(smoother.update(None))
        self.assertEqual(smoother.update((0.6, 0.6)), (0.6, 0.6))


if __name__ == "__main__":
    unittest.main()
