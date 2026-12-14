"""Launch GestureChess.

Examples:
    python main.py
    python main.py --no-camera     # mouse-only mode
    python main.py --camera 1      # use a second webcam
"""

from __future__ import annotations

import argparse
import sys

from gesturechess.config import CAMERA_INDEX
from gesturechess.ui.app import App


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Play chess with hand gestures and a webcam."
    )
    parser.add_argument(
        "--no-camera",
        action="store_true",
        help="Start in mouse-only mode (useful without a webcam).",
    )
    parser.add_argument(
        "--camera",
        type=int,
        default=CAMERA_INDEX,
        metavar="INDEX",
        help=f"Webcam index to use (default: {CAMERA_INDEX}).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        app = App(
            camera_enabled=not args.no_camera,
            camera_index=args.camera,
        )
        app.run()
    except KeyboardInterrupt:
        return 0
    except Exception as exc:
        print(f"GestureChess could not start: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
