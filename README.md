# GestureChess

A complete local chess game controlled by hand gestures. Point with your
index finger to move the cursor, pinch to click, show an open palm to cancel,
and make a fist to pause. Mouse and keyboard controls are always available as
a fallback.

![Python](https://img.shields.io/badge/python-3.10%2B-3776AB)
![Pygame](https://img.shields.io/badge/pygame--ce-2.5.8-5EEAD4)
![MediaPipe](https://img.shields.io/badge/MediaPipe-HandLandmarker-5EEAD4)

## Features

- **Full chess rules** via `python-chess`: legal moves, check, checkmate,
  stalemate, castling, en passant, promotion, insufficient material, the
  50/75-move rules, and threefold/fivefold repetition.
- **Gesture controls** with a mirrored webcam preview, hand skeleton, live
  gesture label, pinch progress ring and FPS counter.
- **Stable recognition**: pinch hysteresis, a three-frame activation window,
  pinch cooldown and cursor smoothing reduce accidental clicks.
- **Two-player local play** with undo, restart and a move-history panel.
- **Polished board**: procedural chess pieces, selected/legal-move/last-move
  highlights, a pulsing check indicator and a gesture aim bracket.
- **Menus and dialogs** for the main menu, gesture guide, pause, promotion
  choice and game-over result.
- **Graceful fallback**: if the webcam or MediaPipe model is unavailable, the
  app explains the problem and keeps working with the mouse.
- **No image assets required**: pieces, sounds and the interface are drawn or
  synthesized procedurally. The only bundled binaries are the MediaPipe model
  and the DejaVu fonts.

## Requirements

- 64-bit Python 3.10 or newer (tested on Python 3.14.10)
- A webcam is optional; the game runs fully with the mouse
- Windows, macOS or Linux (Windows is the primary tested platform)

The project pins the versions used for testing in `requirements.txt`.
`pygame-ce` is a drop-in replacement for `pygame` and is imported as `pygame`.

## Quick start

### Windows

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Or, after the virtual environment exists, double-click `run.bat`.

### macOS / Linux

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
```

Or run `bash run.sh` (use `chmod +x run.sh` first if you prefer `./run.sh`).

### Command-line options

```text
python main.py                 # webcam + gestures, mouse fallback
python main.py --no-camera     # mouse-only mode
python main.py --camera 1      # use a second webcam
```

The camera starts when you first press **Play Game**. The model is loaded
from `assets/models/hand_landmarker.task`; no network connection is used.

## Controls

| Action | Mouse / keyboard | Gesture |
| --- | --- | --- |
| Move the cursor | Move the mouse | Point with the index finger |
| Select a piece | Click your piece | Pinch over your piece |
| Confirm a move | Click a highlighted square | Pinch the highlighted square |
| Cancel a selection | Click the selected piece or an empty square | Open palm |
| Pause / resume | `P`, `Space` or `Esc` | Closed fist |
| Undo | `U`, `Ctrl+Z`, or the Undo button | Pinch the Undo button |
| Restart | `R` or the Restart button | Pinch the Restart button |
| Help | `H` or `F1` | Pinch the Help button |
| Sound on/off | `M` or the speaker button | Pinch the speaker button |
| Promotion | Click a piece, or press `Q` `R` `B` `N` | Pinch a piece card |
| Main menu | Click Menu, or `Esc` then Main Menu | Pinch Menu |

On the menu, `Enter`/`Space` starts or resumes a game, `H` opens the guide,
and `Esc` exits. During a game, `Esc` opens the pause dialog.

## Gesture tips

- Keep your hand roughly 40-70 cm from the camera.
- Use even, front-facing light and avoid pointing the camera at a bright
  window.
- Hold each gesture for a split second. The recognizer deliberately waits for
  three stable frames before acting.
- A pinch is a click, not a drag. Release your fingers before pinching again.
- Pinch the center of a square or button for the most reliable aim.
- The gesture area trims the outer camera margins so every screen corner is
  reachable without leaving the frame.

## Project structure

```text
main.py                         Application entry point and CLI
run.bat / run.sh                Convenience launchers
requirements.txt                Pinned runtime dependencies
assets/
  fonts/                        Bundled DejaVu fonts and license
  models/                       MediaPipe HandLandmarker model
gesturechess/
  config.py                     Camera, gesture, audio and theme settings
  game/chess_engine.py          Chess rules wrapper (no Pygame imports)
  vision/camera.py              Threaded webcam capture and frame cleanup
  vision/hand_tracker.py        MediaPipe Tasks wrapper and preview drawing
  vision/gesture_detector.py    Pure landmark-to-gesture recognition
  vision/vision_service.py      Background camera -> tracking -> events
  ui/app.py                     Main loop, input routing and game state
  ui/menu_view.py               Main menu
  ui/game_view.py               Board, camera card, status and history
  ui/board_view.py              Board geometry, highlights and pieces
  ui/overlay_view.py            Help, pause, promotion and game-over dialogs
  ui/pieces.py                  Cached procedural piece sprites
  ui/audio.py                   Procedural sound effects
  ui/theme.py, widgets.py       Shared visual language and controls
tests/                          Chess, gesture, camera and UI tests
```

## How it works

1. `CameraStream` reads frames on a background thread. Frames are center-cropped
   to 4:3, resized to 640x480 and published with a sequence number.
2. `VisionService` mirrors each frame, runs the MediaPipe HandLandmarker and
   feeds the 21 normalized landmarks to `GestureDetector`.
3. `GestureDetector` classifies pointing, pinch, open palm and fist, applies
   stabilization/cooldown rules, and emits discrete events. The cursor is
   smoothed separately so the board does not jitter.
4. The Pygame loop drains vision events, maps the normalized fingertip to the
   window, and routes the resulting click through the same code as a mouse
   click. This is why gestures can press buttons as well as move pieces.
5. `ChessGame` owns all rules. The UI never edits the board directly; it asks
   for legal targets and calls `attempt_move`, which also handles promotion
   choices and detects game-ending positions.

The vision modules never import Pygame, and the chess engine never imports
OpenCV or MediaPipe. This keeps each layer testable on its own.

## Configuration

Most tuning lives in `gesturechess/config.py`:

- `CAMERA_INDEX`, `CAMERA_WIDTH`, `CAMERA_HEIGHT`, `CAMERA_FPS`
- `PINCH_START_RATIO`, `PINCH_RELEASE_RATIO`, `GESTURE_STABLE_FRAMES`,
  `GESTURE_COOLDOWN_SECONDS`
- `CURSOR_SMOOTHING`, `CURSOR_SNAP_DISTANCE`, `GESTURE_ACTIVE_AREA`
- `SOUND_ENABLED`, `SOUND_VOLUME`
- Window sizes and the color palette

If pinches feel too easy or too hard, adjust the pinch ratios by small amounts
(for example 0.28/0.40 instead of 0.30/0.43) and restart the app.

## Testing

The tests use SDL's dummy video and audio drivers, so no display or speakers
are needed:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -v
```

The suite covers:

- legal moves, castling, en passant, promotion, undo, repetition and draws
- gesture stabilization, pinch release/repinch, palm, fist and hand-loss reset
- camera aspect-ratio and black-border normalization
- a real open-hand photo through MediaPipe and the gesture classifier
- end-to-end UI flows with mouse clicks and synthetic pinch events, including
  promotion, pause, checkmate, undo, restart, help and window resizing

## Troubleshooting

**"Camera unavailable"**

- Close other apps that may be using the webcam (Zoom, Teams, OBS, browsers).
- Check the operating system's camera privacy permission for desktop apps.
- Try another index: `python main.py --camera 1`.
- Unplug and reconnect a USB camera, then restart the app.
- The game remains playable with the mouse; you can also start with
  `--no-camera` to skip camera startup entirely.

**"Hand tracking unavailable"**

- Confirm `assets/models/hand_landmarker.task` exists.
- Reinstall dependencies with
  `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.
- MediaPipe prints its own diagnostic logs to the terminal; the app itself
  keeps the camera preview and mouse controls running.

**The cursor is jumpy**

- Improve the lighting and keep your hand inside the camera frame.
- Hold your pointing finger steadier; the cursor is intentionally smoothed.
- Lower `CURSOR_SMOOTHING` in `gesturechess/config.py` for a smoother, slower
  cursor, or raise it for faster response.

**No sound**

- Press `M` to make sure sound is enabled.
- Check the system output device. If Pygame's mixer cannot start, the game
  silently continues without audio.

## Credits

- Chess rules: [python-chess](https://python-chess.readthedocs.io/)
- Window, rendering and audio: [pygame-ce](https://pyga.me/)
- Camera capture: [OpenCV](https://opencv.org/)
- Hand tracking: [MediaPipe Hand Landmarker](https://developers.google.com/mediapipe/solutions/vision/hand_landmarker)
- Interface and piece glyphs: [DejaVu fonts](https://dejavu-fonts.github.io/),
  bundled with their license in `assets/fonts/`.
