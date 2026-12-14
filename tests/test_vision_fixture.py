"""End-to-end vision test using a real photo instead of a webcam."""

from __future__ import annotations

import unittest
from pathlib import Path

import cv2

from gesturechess.config import (
    HAND_MODEL_PATH,
    PINCH_RELEASE_RATIO,
    PINCH_START_RATIO,
)
from gesturechess.vision.gesture_detector import Gesture, GestureDetector
from gesturechess.vision.hand_tracker import HandTracker

FIXTURE = Path(__file__).parent / "fixtures" / "open_hand.jpg"


@unittest.skipUnless(
    FIXTURE.exists() and HAND_MODEL_PATH.exists(),
    "vision fixture or MediaPipe model is missing",
)
class VisionFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tracker = HandTracker(HAND_MODEL_PATH, max_hands=1)
        cls.image = cv2.imread(str(FIXTURE))
        if cls.image is None:
            raise unittest.SkipTest("could not read the hand fixture")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tracker.close()

    def test_open_hand_is_detected_and_classified(self) -> None:
        detector = GestureDetector(
            pinch_start_ratio=PINCH_START_RATIO,
            pinch_release_ratio=PINCH_RELEASE_RATIO,
            stable_frames=3,
        )
        reading = None
        for index in range(3):
            hand = self.tracker.detect(self.image, index * 33)
            self.assertIsNotNone(hand)
            self.assertGreater(hand.confidence, 0.4)
            reading = detector.update(
                hand.landmarks, hand.handedness, index / 30.0
            )

        self.assertIsNotNone(reading)
        self.assertEqual(reading.gesture, Gesture.OPEN_PALM)
        self.assertEqual(reading.event, Gesture.OPEN_PALM)
        self.assertGreater(reading.pinch_ratio, PINCH_RELEASE_RATIO)


if __name__ == "__main__":
    unittest.main()
