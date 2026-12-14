"""Central configuration for GestureChess.

Keeping tunable values in one place makes it easy to adjust the gesture feel
without touching the game or rendering code.
"""

from __future__ import annotations

from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = PROJECT_ROOT / "assets"
FONT_DIR = ASSETS_DIR / "fonts"
MODEL_PATH = ASSETS_DIR / "models" / "hand_landmarker.task"

# ---------------------------------------------------------------------------
# Application
# ---------------------------------------------------------------------------
APP_NAME = "GestureChess"
APP_VERSION = "1.0.0"
FPS = 60
MIN_WINDOW_WIDTH = 1024
MIN_WINDOW_HEIGHT = 660
DESIGN_WIDTH = 1440
DESIGN_HEIGHT = 900

# ---------------------------------------------------------------------------
# Camera and hand tracking
# ---------------------------------------------------------------------------
CAMERA_INDEX = 0
CAMERA_WIDTH = 640
CAMERA_HEIGHT = 480
CAMERA_FPS = 30
MAX_NUM_HANDS = 1
HAND_MODEL_PATH = MODEL_PATH

# The area of the (already mirrored) camera image that is mapped onto the
# screen. A little margin around the edges gives the user comfortable reach.
# Values are (left, top, right, bottom) in normalized image coordinates.
GESTURE_ACTIVE_AREA = (0.12, 0.10, 0.88, 0.82)

# Exponential smoothing factor for the virtual cursor. Lower is smoother but
# more sluggish; higher is more responsive but noisier.
CURSOR_SMOOTHING = 0.32
# If the fingertip jumps further than this (in normalized units), skip
# smoothing so the cursor follows immediately after the hand reappears.
CURSOR_SNAP_DISTANCE = 0.28

# ---------------------------------------------------------------------------
# Gesture recognition
# ---------------------------------------------------------------------------
# Thumb-to-index distance is divided by the size of the hand, making the
# gesture independent of how close the hand is to the camera.
PINCH_START_RATIO = 0.30
PINCH_RELEASE_RATIO = 0.43
# Number of consecutive video frames a gesture must be seen before it becomes
# active. At 30 fps, 3 frames is about 100 ms.
GESTURE_STABLE_FRAMES = 3
GESTURE_COOLDOWN_SECONDS = 0.28
HAND_LOST_SECONDS = 0.45

# ---------------------------------------------------------------------------
# Audio
# ---------------------------------------------------------------------------
SOUND_ENABLED = True
SOUND_VOLUME = 0.55

# ---------------------------------------------------------------------------
# Theme
# ---------------------------------------------------------------------------
COLORS = {
    # Base surfaces
    "bg_top": (13, 18, 24),
    "bg_bottom": (8, 11, 15),
    "panel": (23, 30, 38),
    "panel_alt": (28, 36, 45),
    "panel_hover": (34, 44, 54),
    "border": (47, 60, 72),
    "border_soft": (37, 48, 58),
    # Text
    "text": (239, 242, 236),
    "text_muted": (151, 165, 174),
    "text_faint": (99, 114, 125),
    # Accents
    "accent": (94, 234, 212),
    "accent_dark": (34, 158, 139),
    "accent_soft": (28, 84, 80),
    "gold": (232, 188, 96),
    "danger": (244, 114, 104),
    "danger_dark": (172, 61, 56),
    # Board
    "board_light": (228, 216, 190),
    "board_dark": (76, 111, 96),
    "board_edge": (16, 22, 25),
    "board_label": (159, 174, 165),
    "board_highlight": (244, 201, 111),
    "board_selected": (86, 231, 184),
    "board_check": (244, 105, 92),
}

# Fonts bundled with the project keep the look consistent across systems.
FONT_REGULAR = FONT_DIR / "DejaVuSans.ttf"
FONT_BOLD = FONT_DIR / "DejaVuSans-Bold.ttf"

# Unicode filled chess glyphs. We render the filled shapes in both colours so
# white and black pieces have the same crisp silhouette.
PIECE_GLYPHS = {
    "p": "\u265f",
    "n": "\u265e",
    "b": "\u265d",
    "r": "\u265c",
    "q": "\u265b",
    "k": "\u265a",
}

PIECE_NAMES = {
    "p": "Pawn",
    "n": "Knight",
    "b": "Bishop",
    "r": "Rook",
    "q": "Queen",
    "k": "King",
}
