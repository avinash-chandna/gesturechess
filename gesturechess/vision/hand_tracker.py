"""MediaPipe hand tracking and webcam-preview annotation."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

try:
    import mediapipe as mp
    from mediapipe.tasks import python as mp_python
    from mediapipe.tasks.python import vision as mp_vision
except Exception as exc:  # pragma: no cover - exercised when deps are missing
    mp = None
    mp_python = None
    mp_vision = None
    _IMPORT_ERROR = exc
else:
    _IMPORT_ERROR = None


class HandTrackerError(RuntimeError):
    """Raised when the hand tracking model cannot be loaded."""


@dataclass(frozen=True)
class DetectedHand:
    landmarks: tuple[tuple[float, float, float], ...]
    handedness: str
    confidence: float


# Standard MediaPipe hand skeleton. Drawing it ourselves keeps the preview
# styling consistent with the rest of the app.
HAND_CONNECTIONS = (
    (0, 1),
    (1, 2),
    (2, 3),
    (3, 4),
    (0, 5),
    (5, 6),
    (6, 7),
    (7, 8),
    (5, 9),
    (9, 10),
    (10, 11),
    (11, 12),
    (9, 13),
    (13, 14),
    (14, 15),
    (15, 16),
    (13, 17),
    (17, 18),
    (18, 19),
    (19, 20),
    (0, 17),
)

FINGERTIPS = {4, 8, 12, 16, 20}


class HandTracker:
    """Thin wrapper around MediaPipe's Tasks HandLandmarker."""

    def __init__(
        self,
        model_path: str | Path,
        max_hands: int = 1,
        min_detection_confidence: float = 0.55,
        min_presence_confidence: float = 0.55,
        min_tracking_confidence: float = 0.55,
    ) -> None:
        if mp is None:
            raise HandTrackerError(
                "MediaPipe could not be imported. Install the dependencies "
                "with: pip install -r requirements.txt"
            ) from _IMPORT_ERROR

        model_path = Path(model_path)
        if not model_path.exists():
            raise HandTrackerError(
                f"Hand tracking model not found: {model_path}\n"
                "Download hand_landmarker.task into assets/models/."
            )

        try:
            options = mp_vision.HandLandmarkerOptions(
                base_options=mp_python.BaseOptions(
                    model_asset_path=str(model_path)
                ),
                running_mode=mp_vision.RunningMode.VIDEO,
                num_hands=max(1, max_hands),
                min_hand_detection_confidence=min_detection_confidence,
                min_hand_presence_confidence=min_presence_confidence,
                min_tracking_confidence=min_tracking_confidence,
            )
            self._landmarker = mp_vision.HandLandmarker.create_from_options(
                options
            )
        except Exception as exc:
            raise HandTrackerError(
                f"Could not start the hand tracking model: {exc}"
            ) from exc

        self._last_timestamp_ms = -1
        self._closed = False

    def detect(
        self, frame_bgr: np.ndarray, timestamp_ms: Optional[int] = None
    ) -> Optional[DetectedHand]:
        """Detect the most prominent hand in a BGR OpenCV frame."""
        if self._closed:
            raise HandTrackerError("Hand tracker has already been closed.")
        if frame_bgr is None or frame_bgr.size == 0:
            return None

        if timestamp_ms is None:
            timestamp_ms = int(cv2.getTickCount() / cv2.getTickFrequency() * 1000)
        # MediaPipe VIDEO mode requires strictly increasing timestamps.
        timestamp_ms = max(int(timestamp_ms), self._last_timestamp_ms + 1)
        self._last_timestamp_ms = timestamp_ms

        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        rgb = np.ascontiguousarray(rgb)
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        result = self._landmarker.detect_for_video(image, timestamp_ms)

        if not result.hand_landmarks:
            return None

        hand = result.hand_landmarks[0]
        handedness = "Unknown"
        confidence = 0.0
        if result.handedness:
            category = result.handedness[0][0]
            handedness = category.category_name or "Unknown"
            confidence = float(category.score or 0.0)

        landmarks = tuple(
            (float(point.x), float(point.y), float(point.z)) for point in hand
        )
        return DetectedHand(landmarks, handedness, confidence)

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            try:
                self._landmarker.close()
            except Exception:
                pass


def annotate_frame(
    frame_bgr: np.ndarray,
    hand: Optional[DetectedHand],
    gesture_name: str = "",
    pinch_distance: float = 0.0,
) -> np.ndarray:
    """Draw a polished hand skeleton onto a copy of the webcam frame."""
    canvas = frame_bgr.copy()
    height, width = canvas.shape[:2]

    # Slight vignette so UI text placed over the preview stays readable.
    overlay = canvas.copy()
    cv2.rectangle(overlay, (0, 0), (width, height), (8, 12, 15), -1)
    cv2.addWeighted(overlay, 0.18, canvas, 0.82, 0, canvas)

    if hand is None:
        return canvas

    points = [
        (int(x * width), int(y * height)) for x, y, _ in hand.landmarks
    ]

    # Draw dark strokes under bright strokes for contrast on any background.
    for start, end in HAND_CONNECTIONS:
        cv2.line(canvas, points[start], points[end], (23, 32, 37), 5, cv2.LINE_AA)
        cv2.line(
            canvas, points[start], points[end], (212, 234, 94), 2, cv2.LINE_AA
        )

    for index, point in enumerate(points):
        radius = 5 if index in FINGERTIPS else 3
        color = (110, 196, 255) if index in (4, 8) else (245, 245, 238)
        cv2.circle(canvas, point, radius + 2, (20, 28, 32), -1, cv2.LINE_AA)
        cv2.circle(canvas, point, radius, color, -1, cv2.LINE_AA)

    if gesture_name.lower() == "pinch":
        midpoint = (
            (points[4][0] + points[8][0]) // 2,
            (points[4][1] + points[8][1]) // 2,
        )
        cv2.line(canvas, points[4], points[8], (90, 220, 255), 3, cv2.LINE_AA)
        cv2.circle(canvas, midpoint, 10, (90, 220, 255), 2, cv2.LINE_AA)

    return canvas
