"""Pygame application controller.

This module owns the window, the main loop, input routing and the small
amount of state that sits between the chess rules, the vision service and the
views. Keeping it separate from the views means the screens stay easy to read.
"""

from __future__ import annotations

import math
import time
from typing import Optional

import chess
import pygame

from ..config import (
    APP_NAME,
    APP_VERSION,
    DESIGN_HEIGHT,
    DESIGN_WIDTH,
    FPS,
    GESTURE_ACTIVE_AREA,
    MIN_WINDOW_HEIGHT,
    MIN_WINDOW_WIDTH,
)
from ..game.chess_engine import ChessGame, MoveResult
from ..vision.gesture_detector import Gesture
from ..vision.vision_service import VisionEvent, VisionService, VisionSnapshot
from .audio import SoundManager
from .game_view import GameView
from .menu_view import MenuView
from .overlay_view import OverlayView
from .pieces import PieceRenderer
from .state import Overlay, PendingPromotion, Screen
from .theme import (
    C,
    Fonts,
    clamp,
    draw_gesture_cursor,
    draw_round_rect,
    draw_text,
    make_vertical_gradient,
)
from .widgets import Button


def _enable_dpi_awareness() -> None:
    """Make the window sharp on high-DPI Windows displays."""
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


class App:
    """The main GestureChess application."""

    def __init__(
        self,
        camera_enabled: bool = True,
        camera_index: int = 0,
        window_size: Optional[tuple[int, int]] = None,
    ) -> None:
        _enable_dpi_awareness()
        pygame.mixer.pre_init(44100, -16, 2, 512)
        pygame.init()
        pygame.display.set_caption(f"{APP_NAME} {APP_VERSION}")

        if window_size is None:
            info = pygame.display.Info()
            width = min(DESIGN_WIDTH, max(MIN_WINDOW_WIDTH, info.current_w - 120))
            height = min(DESIGN_HEIGHT, max(MIN_WINDOW_HEIGHT, info.current_h - 160))
        else:
            width, height = window_size
        width = max(MIN_WINDOW_WIDTH, int(width))
        height = max(MIN_WINDOW_HEIGHT, int(height))
        self.screen = pygame.display.set_mode((width, height), pygame.RESIZABLE)
        pygame.mouse.set_visible(True)

        self.fonts = Fonts()
        self.pieces = PieceRenderer()
        self.audio = SoundManager()
        self.menu_view = MenuView(self.fonts, self.pieces)
        self.game_view = GameView(self.fonts, self.pieces)
        self.overlays = OverlayView(self.fonts, self.pieces)

        self.game = ChessGame()
        self.camera_enabled = camera_enabled
        self.camera_index = camera_index
        self.vision = VisionService(
            camera_index=camera_index, enabled=camera_enabled
        )
        self._vision_started = False
        self._snapshot: VisionSnapshot = self.vision.snapshot()

        self.screen_name = Screen.MENU
        self.overlay = Overlay.NONE
        self.pending_promotion: Optional[PendingPromotion] = None
        self.selected: Optional[chess.Square] = None
        self.legal_targets: set[chess.Square] = set()
        self.selection_source = "mouse"

        self._window_rect = pygame.Rect(0, 0, width, height)
        self._background: Optional[pygame.Surface] = None
        self._mouse_pos = (width // 2, height // 2)
        self.pointer: tuple[float, float] = self._mouse_pos
        self.input_mode = "mouse"
        self._mouse_down = False
        self._last_mouse_move = 0.0
        self._hand_was_visible = False
        self._prev_gesture_pointer: Optional[tuple[float, float]] = None
        self._system_cursor_visible = True

        self._toast_text = ""
        self._toast_color = C["text"]
        self._toast_until = 0.0
        self._game_over_due: Optional[float] = None
        self._running = False

        self._clock = pygame.time.Clock()
        self._layout(width, height)
        self._refresh_menu_label()

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def run(self) -> None:
        """Run until the player closes the window."""
        self._running = True
        try:
            while self._running:
                self._clock.tick(FPS)
                self._handle_events()
                self._update()
                self._draw()
        finally:
            self.shutdown()

    def shutdown(self) -> None:
        try:
            pygame.mouse.set_visible(True)
        except pygame.error:
            pass
        try:
            self.vision.stop()
        finally:
            pygame.quit()

    def _ensure_vision_started(self) -> None:
        if not self._vision_started:
            self.vision.start()
            self._vision_started = True

    # ------------------------------------------------------------------
    # Window and layout
    # ------------------------------------------------------------------
    def _layout(self, width: int, height: int) -> None:
        self._window_rect = pygame.Rect(0, 0, width, height)
        self.menu_view.layout(self._window_rect)
        self.game_view.layout(self._window_rect)
        self.overlays.layout(self._window_rect)
        self._background = make_vertical_gradient(
            (width, height), C["bg_top"], C["bg_bottom"]
        )

    def _on_resize(self, width: int, height: int) -> None:
        width = max(MIN_WINDOW_WIDTH, int(width))
        height = max(MIN_WINDOW_HEIGHT, int(height))
        if width == self._window_rect.width and height == self._window_rect.height:
            return
        try:
            self.screen = pygame.display.set_mode(
                (width, height), pygame.RESIZABLE
            )
        except pygame.error:
            return
        self._layout(width, height)
        self.pointer = self._mouse_pos

    # ------------------------------------------------------------------
    # Per-frame update
    # ------------------------------------------------------------------
    def _update(self) -> None:
        now = time.monotonic()
        self._snapshot = self.vision.snapshot()

        if self.screen_name == Screen.GAME:
            for event in self.vision.drain_events():
                self._on_gesture_event(event)
        else:
            # Gestures only act on the game screen. Draining keeps old pinch
            # events from firing when the player returns to the board.
            self.vision.drain_events()

        self._update_pointer()
        self._update_cursor_visibility()
        self._refresh_menu_label()

        # A gesture selection should not survive a hand that has gone away
        # for several seconds, otherwise the board can look stuck.
        if (
            self.screen_name == Screen.GAME
            and self.overlay == Overlay.NONE
            and self.selected is not None
            and self.selection_source == "gesture"
            and self._snapshot.hand_missing_seconds > 2.5
        ):
            self._clear_selection()
            self._toast("Selection cleared - hand lost", C["gold"])

        if (
            self._game_over_due is not None
            and now >= self._game_over_due
            and self.overlay == Overlay.NONE
            and self.screen_name == Screen.GAME
        ):
            self._game_over_due = None
            self.overlay = Overlay.GAME_OVER
            self.audio.play("game_over")

        if self._toast_until and now >= self._toast_until:
            self._toast_until = 0.0
            self._toast_text = ""

    def _update_pointer(self) -> None:
        snapshot = self._snapshot
        if (
            self.screen_name == Screen.GAME
            and snapshot.hand_visible
            and snapshot.pointer is not None
        ):
            mapped = self._map_gesture_pointer(snapshot.pointer)
            moved = (
                self._prev_gesture_pointer is None
                or math.dist(mapped, self._prev_gesture_pointer) > 6.0
            )
            hand_appeared = not self._hand_was_visible
            if hand_appeared or (
                moved and time.monotonic() - self._last_mouse_move > 0.45
            ):
                self.input_mode = "gesture"
            if self.input_mode == "gesture":
                self.pointer = mapped
            self._prev_gesture_pointer = mapped
            self._hand_was_visible = True
        else:
            if self._hand_was_visible:
                self._hand_was_visible = False
                self._prev_gesture_pointer = None
                if self.input_mode == "gesture":
                    self.input_mode = "mouse"
                    self.pointer = self._mouse_pos
            if self.input_mode == "mouse":
                self.pointer = self._mouse_pos

    def _update_cursor_visibility(self) -> None:
        hide = (
            self.screen_name == Screen.GAME
            and self.input_mode == "gesture"
            and self._snapshot.hand_visible
        )
        want_visible = not hide
        if want_visible != self._system_cursor_visible:
            pygame.mouse.set_visible(want_visible)
            self._system_cursor_visible = want_visible

    def _refresh_menu_label(self) -> None:
        if self.game.is_game_over:
            label = "New Game"
        elif self.game.move_count > 0:
            label = "Resume Game"
        else:
            label = "Play Game"
        self.menu_view.buttons["play"].label = label

    def _map_gesture_pointer(
        self, point: tuple[float, float]
    ) -> tuple[float, float]:
        """Map a normalized fingertip position onto the full window.

        The active area trims unused camera margins so the player can reach
        every corner of the screen comfortably.
        """
        left, top, right, bottom = GESTURE_ACTIVE_AREA
        x = clamp((point[0] - left) / max(0.001, right - left), 0.0, 1.0)
        y = clamp((point[1] - top) / max(0.001, bottom - top), 0.0, 1.0)
        return (
            x * (self._window_rect.width - 1),
            y * (self._window_rect.height - 1),
        )

    # ------------------------------------------------------------------
    # Small actions
    # ------------------------------------------------------------------
    def _toast(
        self,
        text: str,
        color: Optional[tuple[int, int, int]] = None,
        duration: float = 2.4,
    ) -> None:
        self._toast_text = text
        self._toast_color = color or C["text"]
        self._toast_until = time.monotonic() + duration

    def _clear_toast(self) -> None:
        self._toast_text = ""
        self._toast_until = 0.0

    def _clear_selection(self) -> None:
        self.selected = None
        self.legal_targets = set()

    def _select(self, square: chess.Square, source: str) -> None:
        self.selected = square
        self.legal_targets = self.game.legal_targets(square)
        self.selection_source = source
        self.audio.play("click")

    def _toggle_sound(self) -> None:
        self.audio.toggle()
        if not self.audio.available:
            self._toast("Audio unavailable", C["gold"], 1.8)
        elif self.audio.is_on:
            self.audio.play("click")
            self._toast("Sound on", C["text_muted"], 1.4)
        else:
            self._toast("Sound off", C["text_muted"], 1.4)

    # ------------------------------------------------------------------
    # Events
    # ------------------------------------------------------------------
    def _handle_events(self) -> None:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self._running = False
            elif event.type == pygame.VIDEORESIZE:
                self._on_resize(event.w, event.h)
            elif event.type == pygame.MOUSEMOTION:
                self._mouse_pos = event.pos
                if event.rel[0] or event.rel[1]:
                    self._last_mouse_move = time.monotonic()
                    self.input_mode = "mouse"
                    self.pointer = event.pos
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self._mouse_down = True
                self._mouse_pos = event.pos
                self._last_mouse_move = time.monotonic()
                self.input_mode = "mouse"
                self.pointer = event.pos
                self._on_click(event.pos, "mouse")
            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                self._mouse_down = False
            elif event.type == pygame.KEYDOWN:
                self._on_key(event)
            elif event.type == pygame.WINDOWFOCUSLOST:
                self._mouse_down = False

    def _on_key(self, event: pygame.event.Event) -> None:
        key = event.key
        mods = getattr(event, "mod", 0)

        if key == pygame.K_m:
            self._toggle_sound()
            return
        if key == pygame.K_F1:
            if self.overlay == Overlay.HELP:
                self._close_overlay()
            elif self.overlay == Overlay.NONE:
                self.audio.play("click")
                self.overlay = Overlay.HELP
            return
        if key == pygame.K_z and mods & pygame.KMOD_CTRL:
            if self.screen_name == Screen.GAME:
                self._undo()
            return

        if key == pygame.K_ESCAPE:
            if self.overlay != Overlay.NONE:
                self._close_overlay()
            elif self.screen_name == Screen.MENU:
                self._running = False
            else:
                self.audio.play("click")
                self.overlay = Overlay.PAUSE
            return

        if self.overlay == Overlay.PROMOTION:
            choices = {
                pygame.K_q: "q",
                pygame.K_r: "r",
                pygame.K_b: "b",
                pygame.K_n: "n",
            }
            if key in choices:
                self._finish_promotion(choices[key])
            return

        if self.overlay == Overlay.HELP:
            if key in (pygame.K_h, pygame.K_RETURN, pygame.K_SPACE):
                self._close_overlay()
            return

        if self.overlay == Overlay.PAUSE:
            if key in (pygame.K_RETURN, pygame.K_SPACE):
                self._close_overlay()
            elif key == pygame.K_h:
                self.audio.play("click")
                self.overlay = Overlay.HELP
            elif key == pygame.K_u:
                self._undo()
            elif key == pygame.K_r:
                self._restart()
            return

        if self.overlay == Overlay.GAME_OVER:
            if key in (pygame.K_RETURN, pygame.K_SPACE):
                self._close_overlay()
            elif key == pygame.K_h:
                self.audio.play("click")
                self.overlay = Overlay.HELP
            elif key == pygame.K_u:
                self._undo()
            elif key == pygame.K_r:
                self._restart()
            return

        if self.screen_name == Screen.MENU:
            if key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_p):
                self._enter_game()
            elif key == pygame.K_h:
                self.audio.play("click")
                self.overlay = Overlay.HELP
            return

        # No overlay on the game screen.
        if key == pygame.K_h:
            self.audio.play("click")
            self.overlay = Overlay.HELP
        elif key == pygame.K_u:
            self._undo()
        elif key == pygame.K_r:
            self._restart()
        elif key in (pygame.K_p, pygame.K_SPACE):
            self.audio.play("click")
            self.overlay = Overlay.PAUSE

    # ------------------------------------------------------------------
    # Clicks
    # ------------------------------------------------------------------
    def _on_click(self, pos: tuple[float, float], source: str) -> None:
        if self.overlay != Overlay.NONE:
            self._click_overlay(pos)
            return
        if self.screen_name == Screen.MENU:
            button = self._hit_button(self.menu_view.buttons, pos)
            if button is not None:
                self._activate(button.key)
            return

        button = self._hit_button(self.game_view.active_buttons(), pos)
        if button is not None:
            if not button.enabled:
                self.audio.play("error")
                return
            self._activate(button.key)
            return
        self._click_board(pos, source)

    def _click_overlay(self, pos: tuple[float, float]) -> None:
        if self.overlay == Overlay.PROMOTION:
            choice = self.overlays.promotion_choice_at(pos)
            if choice is not None:
                self._finish_promotion(choice)
                return
        button = self._hit_button(
            self.overlays.active_buttons(self.overlay), pos
        )
        if button is not None:
            if button.enabled:
                self._activate(button.key)
            else:
                self.audio.play("error")

    @staticmethod
    def _hit_button(
        buttons: dict[str, Button], pos: tuple[float, float]
    ) -> Optional[Button]:
        for button in buttons.values():
            if button.contains(pos):
                return button
        return None

    def _activate(self, key: str) -> None:
        if key == "play":
            self._enter_game()
        elif key == "quit":
            self._running = False
        elif key in ("menu_help", "header_help"):
            self.audio.play("click")
            self.overlay = Overlay.HELP
        elif key == "sound":
            self._toggle_sound()
        elif key in ("undo", "undo_over"):
            self._undo()
        elif key in ("restart", "pause_restart", "again"):
            self._restart()
        elif key == "game_menu":
            self._enter_menu()
        elif key in ("pause_menu", "gameover_menu"):
            self._enter_menu()
        elif key in ("help_x", "help_close"):
            self._close_overlay()
        elif key in ("pause_close", "pause_resume"):
            self._close_overlay()
        elif key == "gameover_close":
            self._close_overlay()
        elif key in ("promotion_cancel", "promotion_close"):
            self._close_overlay()

    # ------------------------------------------------------------------
    # Game actions
    # ------------------------------------------------------------------
    def _enter_game(self) -> None:
        self._ensure_vision_started()
        fresh = self.game.move_count == 0
        if self.game.is_game_over:
            self.game.reset()
            fresh = True
        self.screen_name = Screen.GAME
        self.overlay = Overlay.NONE
        self.pending_promotion = None
        self._clear_selection()
        self._game_over_due = None
        self.input_mode = "mouse"
        self.pointer = self._mouse_pos
        self._prev_gesture_pointer = None
        self._hand_was_visible = False
        self.vision.drain_events()
        self.audio.play("start" if fresh else "click")

    def _enter_menu(self) -> None:
        self.screen_name = Screen.MENU
        self.overlay = Overlay.NONE
        self.pending_promotion = None
        self._clear_toast()
        self._clear_selection()
        self._game_over_due = None
        self.input_mode = "mouse"
        self.pointer = self._mouse_pos
        self._prev_gesture_pointer = None
        self._hand_was_visible = False
        self.vision.drain_events()
        self.audio.play("click")

    def _restart(self) -> None:
        self.game.reset()
        self._clear_selection()
        self.pending_promotion = None
        self.overlay = Overlay.NONE
        self._game_over_due = None
        self.audio.play("start")
        self._toast("New game - White to move", C["accent"], 1.8)

    def _undo(self) -> None:
        if not self.game.can_undo:
            self.audio.play("error")
            self._toast("Nothing to undo", C["text_muted"], 1.6)
            return
        undone = self.game.last_san
        self.game.undo()
        self._clear_selection()
        self.pending_promotion = None
        self.overlay = Overlay.NONE
        self._game_over_due = None
        self.audio.play("undo")
        self._toast(f"Undid {undone}", C["text_muted"], 1.6)

    def _click_board(self, pos: tuple[float, float], source: str) -> None:
        if self.game.is_game_over:
            self.audio.play("click")
            self.overlay = Overlay.GAME_OVER
            return

        square = self.game_view.board.square_at(pos)
        if square is None:
            if self.selected is not None:
                self._clear_selection()
            return

        piece = self.game.piece_at(square)
        if self.selected is None:
            if piece is not None and piece.color == self.game.turn:
                self._select(square, source)
            elif piece is not None:
                self.audio.play("error")
                self._toast(
                    f"{self.game.turn_name} to move", C["gold"], 1.4
                )
            return

        if square == self.selected:
            self._clear_selection()
            return
        if square in self.legal_targets:
            self._attempt_move(self.selected, square)
            return
        if piece is not None and piece.color == self.game.turn:
            self._select(square, source)
            return

        self.audio.play("error")
        self._toast("That move is not legal", C["danger"], 1.6)

    def _attempt_move(self, source: chess.Square, target: chess.Square) -> None:
        result = self.game.attempt_move(source, target)
        if result.needs_promotion:
            self.pending_promotion = PendingPromotion(
                source, target, self.game.turn
            )
            self.overlay = Overlay.PROMOTION
            self.audio.play("click")
            return
        if not result.ok:
            self.audio.play("error")
            self._toast(result.message or "That move is not legal", C["danger"])
            return
        self._after_move(result)

    def _finish_promotion(self, choice: str) -> None:
        pending = self.pending_promotion
        self.pending_promotion = None
        self.overlay = Overlay.NONE
        if pending is None:
            return
        result = self.game.attempt_move(
            pending.source, pending.target, choice
        )
        if not result.ok:
            self._clear_selection()
            self.audio.play("error")
            self._toast(result.message or "Promotion failed", C["danger"])
            return
        self._after_move(result)

    def _after_move(self, result: MoveResult) -> None:
        self._clear_selection()
        if result.game_over:
            self._game_over_due = time.monotonic() + 0.65
        else:
            self._game_over_due = None
        self.audio.play("capture" if result.captured else "move")
        if result.check and not result.game_over:
            self.audio.play("check")

    def _close_overlay(self) -> None:
        if self.overlay == Overlay.PROMOTION:
            self.pending_promotion = None
            self._clear_selection()
            self._toast("Promotion cancelled", C["gold"], 1.6)
        self.audio.play("click")
        self.overlay = Overlay.NONE

    # ------------------------------------------------------------------
    # Gestures
    # ------------------------------------------------------------------
    def _on_gesture_event(self, event: VisionEvent) -> None:
        if event.gesture == Gesture.PINCH:
            if event.pointer is not None:
                pointer = self._map_gesture_pointer(event.pointer)
            else:
                pointer = self.pointer
            self.input_mode = "gesture"
            self.pointer = pointer
            self._on_click(pointer, "gesture")
        elif event.gesture == Gesture.OPEN_PALM:
            self._on_open_palm()
        elif event.gesture == Gesture.FIST:
            self._on_fist()

    def _on_open_palm(self) -> None:
        if self.overlay != Overlay.NONE:
            self._close_overlay()
            return
        if self.selected is not None:
            self._clear_selection()
            self._toast("Selection cleared", C["text_muted"], 1.2)

    def _on_fist(self) -> None:
        if self.screen_name != Screen.GAME:
            return
        if self.overlay == Overlay.PAUSE:
            self._close_overlay()
        elif self.overlay == Overlay.NONE and not self.game.is_game_over:
            self.audio.play("click")
            self.overlay = Overlay.PAUSE

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------
    def _draw(self) -> None:
        surface = self.screen
        now = pygame.time.get_ticks() / 1000.0
        if self._background is not None:
            surface.blit(self._background, (0, 0))

        pinching = (
            self._snapshot.raw_gesture == Gesture.PINCH
            or self._snapshot.gesture == Gesture.PINCH
        )

        if self.screen_name == Screen.MENU:
            self.menu_view.draw(
                surface, now, self.pointer, self._mouse_down
            )
        else:
            hover_square = None
            if self.overlay == Overlay.NONE:
                hover_square = self.game_view.board.square_at(self.pointer)
            self.game_view.draw(
                surface,
                self.game,
                self._snapshot,
                self.selected,
                self.legal_targets,
                hover_square,
                self.pointer,
                self._mouse_down,
                now,
                no_camera=not self.camera_enabled,
                sound_on=self.audio.is_on,
            )
            if (
                self.overlay == Overlay.NONE
                and self.input_mode == "gesture"
                and self._snapshot.hand_visible
            ):
                self.game_view.board.draw_gesture_aim(
                    surface, hover_square, pinching
                )

        self._draw_toast(surface, now)

        if self.overlay != Overlay.NONE:
            self._draw_overlay(surface)

        if (
            self.screen_name == Screen.GAME
            and self.input_mode == "gesture"
            and self._snapshot.hand_visible
            and self._snapshot.pointer is not None
        ):
            draw_gesture_cursor(
                surface,
                self.pointer,
                True,
                pinching,
                self._snapshot.pinch_progress,
                now,
            )

        pygame.display.flip()

    def _draw_overlay(self, surface: pygame.Surface) -> None:
        dim = pygame.Surface(self._window_rect.size, pygame.SRCALPHA)
        dim.fill((4, 8, 11, 155))
        surface.blit(dim, (0, 0))

        if self.overlay == Overlay.PROMOTION:
            if self.pending_promotion is None:
                self.overlay = Overlay.NONE
                return
            self.overlays.draw_promotion(
                surface,
                self.pending_promotion,
                self.pointer,
                self._mouse_down,
            )
        elif self.overlay == Overlay.PAUSE:
            self.overlays.draw_pause(
                surface, self.pointer, self._mouse_down
            )
        elif self.overlay == Overlay.GAME_OVER:
            self.overlays.draw_game_over(
                surface, self.game, self.pointer, self._mouse_down
            )
        elif self.overlay == Overlay.HELP:
            self.overlays.draw_help(
                surface, self.pointer, self._mouse_down
            )

    def _draw_toast(self, surface: pygame.Surface, now: float) -> None:
        if (
            not self._toast_text
            or self.screen_name != Screen.GAME
            or self.overlay != Overlay.NONE
            or now >= self._toast_until
        ):
            return
        font = self.fonts.get(13, bold=True)
        text_width = font.size(self._toast_text)[0]
        width = min(self._window_rect.width - 40, text_width + 38)
        height = 34
        rect = pygame.Rect(0, 0, width, height)
        header = (
            self.game_view.header_rect
            if self.screen_name == Screen.GAME
            else self.menu_view.header_rect
        )
        rect.center = (self._window_rect.centerx, header.centery)
        draw_round_rect(
            surface, rect, (20, 28, 33), height // 2, self._toast_color, 1
        )
        draw_text(
            surface,
            self._toast_text,
            font,
            self._toast_color,
            rect.center,
            anchor="center",
        )
