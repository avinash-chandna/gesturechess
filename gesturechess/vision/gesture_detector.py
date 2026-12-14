"""Gesture recognition from MediaPipe hand landmarks.

The recognizer is deliberately independent of OpenCV, MediaPipe and Pygame.
It receives 21 normalized landmarks and returns a stable gesture plus a
virtual pointer position. This makes the tricky thresholds easy to unit test.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum
from typing import Optional, Sequence

Point = tuple[float, float]
Landmarks = Sequence[Sequence[float]]

# MediaPipe hand landmark indices.
WRIST = 0
THUMB_CMC = 1
THUMB_MCP = 2
THUMB_IP = 3
THUMB_TIP = 4
INDEX_MCP = 5
INDEX_PIP = 6
INDEX_DIP = 7
INDEX_TIP = 8
MIDDLE_MCP = 9
MIDDLE_PIP = 10
MIDDLE_DIP = 11
MIDDLE_TIP = 12
RING_MCP = 13
RING_PIP = 14
RING_DIP = 15
RING_TIP = 16
PINKY_MCP = 17
PINKY_PIP = 18
PINKY_DIP = 19
PINKY_TIP = 20


class Gesture(str, Enum):
    """The gestures understood by the application."""

    NONE = "none"
    POINT = "point"
    PINCH = "pinch"
    OPEN_PALM = "open_palm"
    FIST = "fist"


@dataclass(frozen=True)
class GestureReading:
    """A single processed frame of hand data."""

    gesture: Gesture
    raw_gesture: Gesture
    pointer: Optional[Point]
    pinch_ratio: float
    pinch_progress: float
    event: Optional[Gesture]
    event_id: int
    handedness: str


def _distance(a: Sequence[float], b: Sequence[float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _angle(a: Sequence[float], b: Sequence[float], c: Sequence[float]) -> float:
    """Angle ABC in degrees."""
    ax, ay = a[0] - b[0], a[1] - b[1]
    cx, cy = c[0] - b[0], c[1] - b[1]
    denominator = math.hypot(ax, ay) * math.hypot(cx, cy)
    if denominator <= 1e-9:
        return 0.0
    cosine = max(-1.0, min(1.0, (ax * cx + ay * cy) / denominator))
    return math.degrees(math.acos(cosine))


def _finger_is_extended(
    landmarks: Landmarks, mcp: int, pip: int, tip: int
) -> bool:
    """A finger is extended when its tip points away from the palm.

    Using the joint angle (rather than only the y coordinate) keeps this
    reliable when the hand is tilted or rotated.
    """
    straightness = _angle(landmarks[mcp], landmarks[pip], landmarks[tip])
    wrist = landmarks[WRIST]
    reach = _distance(landmarks[tip], wrist) > _distance(
        landmarks[pip], wrist
    ) * 1.04
    return straightness > 148.0 and reach


class GestureDetector:
    """Converts noisy per-frame hand shapes into stable gesture events."""

    def __init__(
        self,
        pinch_start_ratio: float = 0.30,
        pinch_release_ratio: float = 0.43,
        stable_frames: int = 3,
        cooldown_seconds: float = 0.28,
    ) -> None:
        if pinch_release_ratio <= pinch_start_ratio:
            raise ValueError("pinch_release_ratio must exceed pinch_start_ratio")
        self.pinch_start_ratio = pinch_start_ratio
        self.pinch_release_ratio = pinch_release_ratio
        self.stable_frames = max(1, stable_frames)
        self.cooldown_seconds = max(0.0, cooldown_seconds)

        self._pinch_latched = False
        self._raw = Gesture.NONE
        self._stable = Gesture.NONE
        self._candidate = Gesture.NONE
        self._candidate_frames = 0
        self._last_pinch_event = -10.0
        self._event_id = 0

    @property
    def stable_gesture(self) -> Gesture:
        return self._stable

    def update(
        self,
        landmarks: Landmarks,
        handedness: str = "Unknown",
        now: float = 0.0,
    ) -> GestureReading:
        """Process one frame containing a detected hand."""
        if len(landmarks) < 21:
            return self.hand_lost(handedness)

        hand_scale = max(
            _distance(landmarks[WRIST], landmarks[MIDDLE_MCP]), 1e-6
        )
        pinch_ratio = (
            _distance(landmarks[THUMB_TIP], landmarks[INDEX_TIP]) / hand_scale
        )
        index_reach = (
            _distance(landmarks[INDEX_TIP], landmarks[WRIST]) / hand_scale
        )

        extended = {
            "index": _finger_is_extended(
                landmarks, INDEX_MCP, INDEX_PIP, INDEX_TIP
            ),
            "middle": _finger_is_extended(
                landmarks, MIDDLE_MCP, MIDDLE_PIP, MIDDLE_TIP
            ),
            "ring": _finger_is_extended(
                landmarks, RING_MCP, RING_PIP, RING_TIP
            ),
            "pinky": _finger_is_extended(
                landmarks, PINKY_MCP, PINKY_PIP, PINKY_TIP
            ),
        }
        extended_count = sum(extended.values())

        # A small amount of hysteresis stops a pinch from flickering on and
        # off at the threshold boundary.
        if self._pinch_latched:
            if pinch_ratio > self.pinch_release_ratio or index_reach < 0.82:
                self._pinch_latched = False
        else:
            if pinch_ratio < self.pinch_start_ratio and index_reach > 0.86:
                self._pinch_latched = True

        if self._pinch_latched:
            raw = Gesture.PINCH
        elif extended_count == 0:
            raw = Gesture.FIST
        elif extended_count >= 3:
            raw = Gesture.OPEN_PALM
        elif extended["index"] and not extended["middle"]:
            raw = Gesture.POINT
        else:
            raw = Gesture.NONE

        self._raw = raw
        event = self._stabilize(raw, now)

        # Use the middle of a pinch as the pointer so the cursor does not
        # visibly slide while the fingers close. Otherwise use the index tip.
        if raw == Gesture.PINCH:
            pointer = (
                (landmarks[THUMB_TIP][0] + landmarks[INDEX_TIP][0]) / 2.0,
                (landmarks[THUMB_TIP][1] + landmarks[INDEX_TIP][1]) / 2.0,
            )
        else:
            pointer = (
                float(landmarks[INDEX_TIP][0]),
                float(landmarks[INDEX_TIP][1]),
            )

        progress = 0.0
        if raw == Gesture.PINCH and self._candidate == Gesture.PINCH:
            progress = min(1.0, self._candidate_frames / self.stable_frames)

        return GestureReading(
            gesture=self._stable,
            raw_gesture=raw,
            pointer=pointer,
            pinch_ratio=pinch_ratio,
            pinch_progress=progress,
            event=event,
            event_id=self._event_id,
            handedness=handedness,
        )

    def hand_lost(self, handedness: str = "Unknown") -> GestureReading:
        """Reset transient state when the hand leaves the frame.

        A selection in the chess UI is intentionally *not* affected; only the
        gesture state is cleared. The user can bring their hand back and keep
        playing.
        """
        self._raw = Gesture.NONE
        self._stable = Gesture.NONE
        self._candidate = Gesture.NONE
        self._candidate_frames = 0
        self._pinch_latched = False
        return GestureReading(
            gesture=Gesture.NONE,
            raw_gesture=Gesture.NONE,
            pointer=None,
            pinch_ratio=0.0,
            pinch_progress=0.0,
            event=None,
            event_id=self._event_id,
            handedness=handedness,
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _stabilize(self, raw: Gesture, now: float) -> Optional[Gesture]:
        """Require consecutive frames before changing the active gesture."""
        if raw == self._candidate:
            self._candidate_frames += 1
        else:
            self._candidate = raw
            self._candidate_frames = 1

        if self._candidate_frames < self.stable_frames:
            return None
        if self._stable == raw:
            return None

        previous = self._stable
        self._stable = raw
        event: Optional[Gesture] = None

        if raw == Gesture.PINCH and previous != Gesture.PINCH:
            if now - self._last_pinch_event >= self.cooldown_seconds:
                event = Gesture.PINCH
                self._last_pinch_event = now
        elif raw == Gesture.OPEN_PALM and previous != Gesture.OPEN_PALM:
            event = Gesture.OPEN_PALM
        elif raw == Gesture.FIST and previous != Gesture.FIST:
            event = Gesture.FIST

        if event is not None:
            self._event_id += 1
        return event


class CursorSmoother:
    """Frame-rate independent smoothing for the virtual cursor."""

    def __init__(
        self,
        smoothing: float = 0.32,
        snap_distance: float = 0.28,
    ) -> None:
        self.smoothing = max(0.01, min(1.0, smoothing))
        self.snap_distance = snap_distance
        self._value: Optional[Point] = None

    def reset(self) -> None:
        self._value = None

    def update(
        self, point: Optional[Point], dt: float = 1.0 / 30.0
    ) -> Optional[Point]:
        if point is None:
            self._value = None
            return None
        point = (float(point[0]), float(point[1]))
        if self._value is None:
            self._value = point
            return point

        dx = point[0] - self._value[0]
        dy = point[1] - self._value[1]
        distance = math.hypot(dx, dy)
        if distance > self.snap_distance:
            self._value = point
            return point

        # Convert the 60 fps smoothing constant to the actual frame duration.
        steps = max(1.0, dt * 60.0)
        alpha = 1.0 - (1.0 - self.smoothing) ** steps
        # Small precise movements stay smooth; big swipes get a little boost.
        alpha = min(0.92, alpha + min(0.25, distance * 0.6))
        self._value = (
            self._value[0] + dx * alpha,
            self._value[1] + dy * alpha,
        )
        return self._value
