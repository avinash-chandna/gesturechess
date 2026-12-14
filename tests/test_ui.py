"""Headless integration tests for the Pygame application.

The tests use SDL's dummy video/audio drivers, so they run on a build server
or over SSH without a display or speakers.
"""

from __future__ import annotations

import os
import time
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import chess
import pygame

from gesturechess.config import GESTURE_ACTIVE_AREA
from gesturechess.ui.app import App
from gesturechess.ui.state import Overlay, Screen
from gesturechess.vision.gesture_detector import Gesture
from gesturechess.vision.vision_service import VisionEvent


class AppTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = App(camera_enabled=False, window_size=(1280, 800))
        cls.app.audio.enabled = False

    @classmethod
    def tearDownClass(cls) -> None:
        cls.app.vision.stop()
        pygame.quit()

    def setUp(self) -> None:
        self.app.game.reset()
        self.app.screen_name = Screen.MENU
        self.app.overlay = Overlay.NONE
        self.app.pending_promotion = None
        self.app._clear_toast()
        self.app._clear_selection()
        self.app._game_over_due = None
        self.app.input_mode = "mouse"
        self.app._draw()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def click_square(self, square: chess.Square) -> None:
        pos = self.app.game_view.board.square_center(square)
        self.app._on_click(pos, "mouse")

    def gesture_event(self, square: chess.Square) -> None:
        """Send a pinch event aimed at a board square."""
        screen_x, screen_y = self.app.game_view.board.square_center(square)
        width, height = self.app._window_rect.size
        left, top, right, bottom = GESTURE_ACTIVE_AREA
        point = (
            left + (screen_x / width) * (right - left),
            top + (screen_y / height) * (bottom - top),
        )
        self.app._on_gesture_event(
            VisionEvent(Gesture.PINCH, point, time.monotonic())
        )

    # ------------------------------------------------------------------
    # Tests
    # ------------------------------------------------------------------
    def test_menu_play_button_enters_game(self) -> None:
        button = self.app.menu_view.buttons["play"]
        self.app._on_click(button.rect.center, "mouse")
        self.assertIs(self.app.screen_name, Screen.GAME)
        self.assertEqual(self.app.game.move_count, 0)
        self.app._draw()

    def test_menu_entry_clears_game_toast(self) -> None:
        self.app._enter_game()
        self.app._toast("New game - White to move", duration=30.0)
        self.assertTrue(self.app._toast_text)
        self.app._enter_menu()
        self.assertFalse(self.app._toast_text)
        self.app._draw()

    def test_mouse_move_and_undo(self) -> None:
        self.app._enter_game()
        self.click_square(chess.E2)
        self.assertEqual(self.app.selected, chess.E2)
        self.assertIn(chess.E4, self.app.legal_targets)
        self.click_square(chess.E4)
        self.assertEqual(self.app.game.move_count, 1)
        self.assertEqual(self.app.game.last_san, "e4")
        self.assertIsNone(self.app.selected)
        self.app._draw()

        self.app._undo()
        self.assertEqual(self.app.game.move_count, 0)
        self.app._draw()

    def test_gesture_pinch_selects_and_moves(self) -> None:
        self.app._enter_game()
        self.gesture_event(chess.G1)
        self.assertEqual(self.app.selected, chess.G1)
        self.assertEqual(self.app.selection_source, "gesture")
        self.app._draw()
        self.gesture_event(chess.F3)
        self.assertEqual(self.app.game.last_san, "Nf3")
        self.assertIsNone(self.app.selected)

    def test_open_palm_clears_selection_and_closes_pause(self) -> None:
        self.app._enter_game()
        self.click_square(chess.D2)
        self.assertIsNotNone(self.app.selected)
        self.app._on_open_palm()
        self.assertIsNone(self.app.selected)

        self.app._on_fist()
        self.assertIs(self.app.overlay, Overlay.PAUSE)
        self.app._on_open_palm()
        self.assertIs(self.app.overlay, Overlay.NONE)

    def test_promotion_choice(self) -> None:
        self.app._enter_game()
        self.app.game.board = chess.Board("4k3/P7/8/8/8/8/8/4K3 w - - 0 1")
        self.app.game._san_history.clear()
        self.app.game.last_move = None

        self.click_square(chess.A7)
        self.click_square(chess.A8)
        self.assertIs(self.app.overlay, Overlay.PROMOTION)
        self.assertIsNotNone(self.app.pending_promotion)
        self.app._draw()

        self.app._finish_promotion("q")
        self.assertIs(self.app.overlay, Overlay.NONE)
        piece = self.app.game.piece_at(chess.A8)
        self.assertIsNotNone(piece)
        self.assertEqual(piece.piece_type, chess.QUEEN)
        self.app._draw()

    def test_checkmate_overlay_undo_and_restart(self) -> None:
        self.app._enter_game()
        for source, target in (
            (chess.F2, chess.F3),
            (chess.E7, chess.E5),
            (chess.G2, chess.G4),
            (chess.D8, chess.H4),
        ):
            self.app._attempt_move(source, target)
        self.assertTrue(self.app.game.is_game_over)
        self.assertEqual(self.app.game.outcome_title, "Checkmate")

        self.app._game_over_due = time.monotonic() - 1.0
        self.app._update()
        self.assertIs(self.app.overlay, Overlay.GAME_OVER)
        self.app._draw()

        self.app._undo()
        self.assertFalse(self.app.game.is_game_over)
        self.assertIs(self.app.overlay, Overlay.NONE)

        self.app._restart()
        self.assertEqual(self.app.game.move_count, 0)
        self.assertIsNone(self.app.game.last_move)
        self.app._draw()

    def test_help_overlay_buttons(self) -> None:
        self.app._enter_game()
        self.app.overlay = Overlay.HELP
        self.app._draw()
        close = self.app.overlays.help_buttons["help_close"]
        self.app._on_click(close.rect.center, "mouse")
        self.assertIs(self.app.overlay, Overlay.NONE)

    def test_resize_keeps_layout_valid(self) -> None:
        self.app._on_resize(1024, 660)
        self.assertGreaterEqual(self.app.game_view.board.square_size, 40)
        self.assertGreaterEqual(self.app.game_view.history_card.height, 0)
        self.app._enter_game()
        self.app._draw()
        self.app._on_resize(1600, 1000)
        self.assertGreaterEqual(self.app.game_view.board.square_size, 60)
        self.app._draw()

    def test_game_screen_can_be_drawn_without_camera(self) -> None:
        self.app._enter_game()
        self.app._update()
        self.app._draw()
        self.assertIsNotNone(self.app.screen)


if __name__ == "__main__":
    unittest.main()
