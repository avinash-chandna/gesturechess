"""Threaded webcam capture.

The camera runs in its own daemon thread so a slow frame never freezes the
Pygame UI. Frames are replaced atomically under a lock and are never modified
after being handed out.
"""

from __future__ import annotations

import sys
import threading
import time
from typing import Optional

import cv2
import numpy as np


def crop_black_borders(
    frame: np.ndarray,
    threshold: int = 3,
    max_fraction: float = 0.2,
) -> np.ndarray:
    """Trim uniform black strips some webcams add around the image.

    The check is deliberately conservative: a border is only removed when
    every pixel in that row/column is nearly black, and no more than a fifth
    of the frame is trimmed from any side. A dark room therefore cannot make
    the preview zoom into the middle of the picture.
    """
    if frame is None or frame.size == 0:
        return frame

    height, width = frame.shape[:2]
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    column_max = gray.max(axis=0)
    row_max = gray.max(axis=1)

    def bounds(values: np.ndarray, limit: int) -> tuple[int, int]:
        bright = np.flatnonzero(values > threshold)
        if bright.size == 0:
            return 0, limit
        return int(bright[0]), int(bright[-1]) + 1

    x0, x1 = bounds(column_max, width)
    y0, y1 = bounds(row_max, height)
    max_x = int(width * max_fraction)
    max_y = int(height * max_fraction)
    x0, x1 = min(x0, max_x), max(x1, width - max_x)
    y0, y1 = min(y0, max_y), max(y1, height - max_y)

    if x1 - x0 < width * 0.5 or y1 - y0 < height * 0.5:
        return frame
    if x0 == 0 and y0 == 0 and x1 == width and y1 == height:
        return frame
    return frame[y0:y1, x0:x1]


def fit_frame_to_size(
    frame: np.ndarray, width: int, height: int
) -> np.ndarray:
    """Center-crop to the target aspect ratio, then resize.

    Webcams often ignore the requested resolution and return 16:9 frames.
    Stretching those to 4:3 makes faces look wide and adds letterbox bars to
    the preview, so crop the extra edges first.
    """
    if frame is None or frame.size == 0 or width <= 0 or height <= 0:
        return frame

    source_height, source_width = frame.shape[:2]
    target_ratio = width / height
    source_ratio = source_width / source_height
    if abs(source_ratio - target_ratio) > 0.01:
        if source_ratio > target_ratio:
            crop_width = max(1, int(round(source_height * target_ratio)))
            left = (source_width - crop_width) // 2
            frame = frame[:, left : left + crop_width]
        else:
            crop_height = max(1, int(round(source_width / target_ratio)))
            top = (source_height - crop_height) // 2
            frame = frame[top : top + crop_height, :]

    if frame.shape[1] != width or frame.shape[0] != height:
        frame = cv2.resize(
            frame, (width, height), interpolation=cv2.INTER_AREA
        )
    return frame


class CameraStream:
    """A small, resilient wrapper around ``cv2.VideoCapture``."""

    def __init__(
        self,
        index: int = 0,
        width: int = 640,
        height: int = 480,
        fps: int = 30,
    ) -> None:
        self.index = index
        self.width = width
        self.height = height
        self.fps = fps
        self.error: Optional[str] = None

        self._capture: Optional[cv2.VideoCapture] = None
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._frame: Optional[np.ndarray] = None
        self._frame_id = 0
        self._frame_time = 0.0
        self._ready = threading.Event()

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self.error = None
        self._ready.clear()
        self._thread = threading.Thread(
            target=self._run, name="camera-capture", daemon=True
        )
        self._thread.start()

    def wait_until_ready(self, timeout: float = 2.0) -> bool:
        """Wait briefly for the first frame or an error."""
        return self._ready.wait(timeout)

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._release_capture()

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive() and not self.error)

    # ------------------------------------------------------------------
    # Frame access
    # ------------------------------------------------------------------
    def latest(self) -> tuple[Optional[np.ndarray], int, float]:
        """Return the newest frame, its sequence number, and capture time."""
        with self._lock:
            return self._frame, self._frame_id, self._frame_time

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------
    def _run(self) -> None:
        try:
            self._capture = self._open_capture()
        except Exception as exc:
            self.error = f"Could not open the webcam: {exc}"
            self._ready.set()
            return

        if self._capture is None or not self._capture.isOpened():
            self.error = (
                "No webcam available. Close other apps that may be using it, "
                "then restart GestureChess."
            )
            self._release_capture()
            self._ready.set()
            return

        failures = 0
        while not self._stop_event.is_set():
            ok, frame = self._capture.read()
            if not ok or frame is None:
                failures += 1
                if failures >= 20:
                    self.error = (
                        "The webcam stopped sending frames. Check the cable "
                        "or camera permissions and restart the app."
                    )
                    break
                time.sleep(0.03)
                continue

            failures = 0
            # Some Windows drivers ignore the requested capture resolution.
            # Normalize the frame size so the rest of the app stays predictable.
            frame = crop_black_borders(frame)
            frame = fit_frame_to_size(frame, self.width, self.height)
            now = time.monotonic()
            with self._lock:
                self._frame = frame
                self._frame_id += 1
                self._frame_time = now
            self._ready.set()

        self._release_capture()
        self._ready.set()

    def _open_capture(self) -> Optional[cv2.VideoCapture]:
        """Try sensible backends in order, starting with the platform default."""
        backends: list[int]
        if sys.platform.startswith("win"):
            # Media Foundation generally delivers 30 fps on Windows, while
            # DirectShow can fall back to a slow 10 fps mode on some webcams.
            backends = [cv2.CAP_MSMF, cv2.CAP_DSHOW, cv2.CAP_ANY]
        else:
            backends = [cv2.CAP_ANY]

        for backend in backends:
            capture = cv2.VideoCapture(self.index, backend)
            if capture.isOpened():
                capture.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
                capture.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
                capture.set(cv2.CAP_PROP_FPS, self.fps)
                capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                # A short warm-up avoids publishing an empty first frame on
                # some Windows webcam drivers.
                for _ in range(2):
                    ok, _frame = capture.read()
                    if ok:
                        return capture
                    time.sleep(0.03)
                capture.release()
            else:
                capture.release()
        return None

    def _release_capture(self) -> None:
        capture = self._capture
        self._capture = None
        if capture is not None:
            try:
                capture.release()
            except Exception:
                pass
