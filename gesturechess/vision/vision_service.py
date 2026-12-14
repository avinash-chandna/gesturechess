"""Background vision pipeline: camera -> MediaPipe -> gestures.

The Pygame UI reads immutable snapshots and drains discrete gesture events.
No Pygame objects ever enter this module, keeping computer vision and the
chess UI cleanly separated.
"""

from __future__ import annotations

import queue
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Optional

import cv2
import numpy as np

from ..config import (
    CAMERA_FPS,
    CAMERA_HEIGHT,
    CAMERA_INDEX,
    CAMERA_WIDTH,
    CURSOR_SMOOTHING,
    CURSOR_SNAP_DISTANCE,
    GESTURE_COOLDOWN_SECONDS,
    GESTURE_STABLE_FRAMES,
    HAND_MODEL_PATH,
    MAX_NUM_HANDS,
    PINCH_RELEASE_RATIO,
    PINCH_START_RATIO,
)
from .camera import CameraStream
from .gesture_detector import (
    CursorSmoother,
    Gesture,
    GestureDetector,
    GestureReading,
    Point,
)
from .hand_tracker import HandTracker, annotate_frame


@dataclass(frozen=True)
class VisionEvent:
    """A click/pause/cancel event produced by a stable gesture."""

    gesture: Gesture
    pointer: Optional[Point]
    timestamp: float
    pinch_ratio: float = 0.0


@dataclass(frozen=True)
class VisionSnapshot:
    """Everything the UI needs to draw the camera card and cursor."""

    frame_bgr: Optional[np.ndarray]
    frame_id: int
    gesture: Gesture = Gesture.NONE
    raw_gesture: Gesture = Gesture.NONE
    pointer: Optional[Point] = None
    pinch_progress: float = 0.0
    pinch_ratio: float = 0.0
    hand_visible: bool = False
    hand_missing_seconds: float = 0.0
    handedness: str = ""
    camera_status: str = "Camera off"
    error: Optional[str] = None
    fps: float = 0.0
    updated_at: float = 0.0


class VisionService:
    """Owns the camera and vision threads for one game session."""

    def __init__(
        self,
        camera_index: int = CAMERA_INDEX,
        width: int = CAMERA_WIDTH,
        height: int = CAMERA_HEIGHT,
        fps: int = CAMERA_FPS,
        enabled: bool = True,
    ) -> None:
        self.enabled = enabled
        self._camera = CameraStream(camera_index, width, height, fps)

        self._lock = threading.Lock()
        self._events: "queue.Queue[VisionEvent]" = queue.Queue()
        self._snapshot = VisionSnapshot(
            frame_bgr=None,
            frame_id=0,
            camera_status="Starting camera..." if enabled else "Mouse mode",
        )
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._detector = GestureDetector(
            pinch_start_ratio=PINCH_START_RATIO,
            pinch_release_ratio=PINCH_RELEASE_RATIO,
            stable_frames=GESTURE_STABLE_FRAMES,
            cooldown_seconds=GESTURE_COOLDOWN_SECONDS,
        )
        self._smoother = CursorSmoother(
            smoothing=CURSOR_SMOOTHING, snap_distance=CURSOR_SNAP_DISTANCE
        )
        self._tracker: Optional[HandTracker] = None
        self._tracker_error: Optional[str] = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def start(self) -> None:
        if not self.enabled:
            self._publish(
                VisionSnapshot(
                    frame_bgr=None,
                    frame_id=0,
                    camera_status="Mouse mode",
                )
            )
            return
        if self._thread and self._thread.is_alive():
            return

        self._stop_event.clear()
        self._camera.start()
        self._thread = threading.Thread(
            target=self._run, name="vision-worker", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._camera.stop()
        if self._tracker is not None:
            self._tracker.close()
            self._tracker = None

    def close(self) -> None:
        self.stop()

    # ------------------------------------------------------------------
    # Data access
    # ------------------------------------------------------------------
    def snapshot(self) -> VisionSnapshot:
        with self._lock:
            return self._snapshot

    def drain_events(self) -> list[VisionEvent]:
        events: list[VisionEvent] = []
        while True:
            try:
                events.append(self._events.get_nowait())
            except queue.Empty:
                return events

    # ------------------------------------------------------------------
    # Worker
    # ------------------------------------------------------------------
    def _run(self) -> None:
        # Load the model while the camera warms up. A model error does not
        # stop the camera preview or mouse controls.
        try:
            self._tracker = HandTracker(
                HAND_MODEL_PATH, max_hands=MAX_NUM_HANDS
            )
        except Exception as exc:
            self._tracker_error = (
                "Hand tracking unavailable. Mouse controls still work. "
                f"Details: {exc}"
            )
            self._tracker = None

        last_frame_id = -1
        last_processed = time.monotonic()
        last_hand_seen = 0.0
        fps_times: deque[float] = deque()

        try:
            while not self._stop_event.is_set():
                if self._camera.error:
                    self._publish(
                        VisionSnapshot(
                            frame_bgr=self._snapshot.frame_bgr,
                            frame_id=self._snapshot.frame_id,
                            camera_status="Camera unavailable",
                            error=self._camera.error,
                            updated_at=time.monotonic(),
                        )
                    )
                    break

                frame, frame_id, _captured_at = self._camera.latest()
                if frame is None or frame_id == last_frame_id:
                    self._publish_status(
                        "Starting camera..." if frame is None else "Camera active",
                        error=self._tracker_error,
                    )
                    time.sleep(0.01)
                    continue

                last_frame_id = frame_id
                now = time.monotonic()
                dt = max(1.0 / 120.0, min(0.2, now - last_processed))
                last_processed = now

                # Mirror once, before tracking, so on-screen movement and the
                # virtual cursor both feel like looking in a mirror.
                mirrored = cv2.flip(frame, 1)
                reading: Optional[GestureReading] = None
                hand = None
                if self._tracker is not None:
                    try:
                        hand = self._tracker.detect(
                            mirrored, int(now * 1000)
                        )
                    except Exception as exc:
                        self._tracker_error = (
                            "Hand tracking stopped unexpectedly. Mouse "
                            f"controls still work. Details: {exc}"
                        )
                        try:
                            self._tracker.close()
                        except Exception:
                            pass
                        self._tracker = None

                if hand is not None:
                    reading = self._detector.update(
                        hand.landmarks, hand.handedness, now
                    )
                    pointer = self._smoother.update(reading.pointer, dt)
                    last_hand_seen = now
                    hand_missing = 0.0
                    annotated = annotate_frame(
                        mirrored,
                        hand,
                        reading.gesture.value,
                        reading.pinch_ratio,
                    )
                    if reading.event is not None:
                        self._events.put(
                            VisionEvent(
                                gesture=reading.event,
                                pointer=pointer,
                                timestamp=now,
                                pinch_ratio=reading.pinch_ratio,
                            )
                        )
                else:
                    self._detector.hand_lost()
                    self._smoother.reset()
                    reading = None
                    pointer = None
                    hand_missing = (
                        now - last_hand_seen if last_hand_seen else 0.0
                    )
                    annotated = annotate_frame(mirrored, None)

                fps_times.append(now)
                while fps_times and now - fps_times[0] > 1.0:
                    fps_times.popleft()
                fps = (
                    max(0.0, (len(fps_times) - 1) / (fps_times[-1] - fps_times[0]))
                    if len(fps_times) > 1
                    else 0.0
                )

                self._publish(
                    VisionSnapshot(
                        frame_bgr=annotated,
                        frame_id=frame_id,
                        gesture=reading.gesture if reading else Gesture.NONE,
                        raw_gesture=reading.raw_gesture
                        if reading
                        else Gesture.NONE,
                        pointer=pointer,
                        pinch_progress=reading.pinch_progress
                        if reading
                        else 0.0,
                        pinch_ratio=reading.pinch_ratio if reading else 0.0,
                        hand_visible=hand is not None,
                        hand_missing_seconds=hand_missing,
                        handedness=hand.handedness if hand else "",
                        camera_status="Camera active",
                        error=self._tracker_error,
                        fps=fps,
                        updated_at=now,
                    )
                )
                time.sleep(0.001)
        except Exception as exc:  # pragma: no cover - defensive thread guard
            self._publish(
                VisionSnapshot(
                    frame_bgr=None,
                    frame_id=last_frame_id,
                    camera_status="Vision error",
                    error=f"Vision pipeline stopped: {exc}",
                    updated_at=time.monotonic(),
                )
            )
        finally:
            if self._tracker is not None:
                try:
                    self._tracker.close()
                except Exception:
                    pass
                self._tracker = None

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _publish(self, snapshot: VisionSnapshot) -> None:
        with self._lock:
            self._snapshot = snapshot

    def _publish_status(
        self, camera_status: str, error: Optional[str] = None
    ) -> None:
        previous = self._snapshot
        self._publish(
            VisionSnapshot(
                frame_bgr=previous.frame_bgr,
                frame_id=previous.frame_id,
                gesture=previous.gesture,
                raw_gesture=previous.raw_gesture,
                pointer=previous.pointer,
                pinch_progress=previous.pinch_progress,
                pinch_ratio=previous.pinch_ratio,
                hand_visible=previous.hand_visible,
                hand_missing_seconds=previous.hand_missing_seconds,
                handedness=previous.handedness,
                camera_status=camera_status,
                error=error,
                fps=previous.fps,
                updated_at=previous.updated_at,
            )
        )
