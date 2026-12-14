"""The in-game screen: board, camera card, status, controls and history."""

from __future__ import annotations

from typing import Optional, Set

import chess
import numpy as np
import pygame

from ..config import HAND_LOST_SECONDS
from ..game.chess_engine import ChessGame
from ..vision.gesture_detector import Gesture
from ..vision.vision_service import VisionSnapshot
from .board_view import BoardView
from .pieces import PieceRenderer
from .theme import (
    C,
    Fonts,
    clamp,
    draw_alpha_rect,
    draw_panel,
    draw_pill,
    draw_round_rect,
    draw_text,
    draw_text_alpha,
    draw_wrapped_text,
)
from .widgets import Button, IconButton, draw_icon


class GameView:
    """Layout and drawing for the chess game screen."""

    def __init__(self, fonts: Fonts, pieces: PieceRenderer) -> None:
        self.fonts = fonts
        self.pieces = pieces
        self.board = BoardView(pieces, fonts)
        self.window = pygame.Rect(0, 0, 0, 0)
        self.scale = 1.0

        self.header_rect = pygame.Rect(0, 0, 0, 0)
        self.board_outer = pygame.Rect(0, 0, 0, 0)
        self.sidebar = pygame.Rect(0, 0, 0, 0)
        self.camera_card = pygame.Rect(0, 0, 0, 0)
        self.turn_card = pygame.Rect(0, 0, 0, 0)
        self.controls_rect = pygame.Rect(0, 0, 0, 0)
        self.history_card = pygame.Rect(0, 0, 0, 0)

        self.header_buttons: dict[str, Button] = {}
        self.action_buttons: dict[str, Button] = {}
        self._preview_cache: Optional[tuple[tuple[int, int, int], pygame.Surface]] = None

    def fs(self, size: float) -> int:
        return max(9, int(round(size * self.scale)))

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------
    def layout(self, window: pygame.Rect) -> None:
        self.window = pygame.Rect(window)
        w, h = window.width, window.height
        self.scale = clamp(min(w / 1440, h / 900), 0.8, 1.15)
        margin = int(clamp(w * 0.022, 16, 34))
        header_h = int(clamp(h * 0.08, 52, 72))

        self.header_rect = pygame.Rect(
            margin, margin, w - margin * 2, header_h
        )
        content_top = self.header_rect.bottom + self.fs(12)
        content_bottom = h - margin
        available_h = max(240, content_bottom - content_top)

        sidebar_w = int(clamp(w * 0.285, 300, 405))
        gap = int(clamp(w * 0.018, 14, 28))
        board_avail_w = w - margin * 2 - sidebar_w - gap
        board_size = max(260, min(available_h, board_avail_w))
        group_w = board_size + gap + sidebar_w
        group_x = (w - group_w) // 2

        self.board_outer = pygame.Rect(
            group_x, content_top, board_size, available_h
        )
        # Keep the board card square; centre it vertically in the available
        # space (normally available_h and board_size are equal).
        self.board_outer.height = board_size
        self.board_outer.y = content_top + (available_h - board_size) // 2
        self.board.set_outer_rect(self.board_outer)

        self.sidebar = pygame.Rect(
            group_x + board_size + gap, content_top, sidebar_w, available_h
        )

        gap_y = self.fs(9)
        camera_h = min(
            int(sidebar_w * 0.72), int(available_h * 0.36)
        )
        camera_h = max(150, camera_h)
        turn_h = int(clamp(available_h * 0.11, 64, 84))
        controls_h = max(38, self.fs(43))
        history_h = max(
            130, available_h - camera_h - turn_h - controls_h - gap_y * 3
        )
        # If space is tight, let history take priority over the preview.
        if history_h < 150:
            camera_h = max(130, camera_h - (150 - history_h))
            history_h = max(
                130,
                available_h - camera_h - turn_h - controls_h - gap_y * 3,
            )

        self.camera_card = pygame.Rect(
            self.sidebar.x, self.sidebar.y, sidebar_w, camera_h
        )
        y = self.camera_card.bottom + gap_y
        self.turn_card = pygame.Rect(self.sidebar.x, y, sidebar_w, turn_h)
        y = self.turn_card.bottom + gap_y
        self.controls_rect = pygame.Rect(
            self.sidebar.x, y, sidebar_w, controls_h
        )
        y = self.controls_rect.bottom + gap_y
        self.history_card = pygame.Rect(
            self.sidebar.x, y, sidebar_w, max(0, self.sidebar.bottom - y)
        )

        # Header icon buttons.
        icon_size = int(clamp(header_h * 0.56, 30, 40))
        sound = IconButton(
            "sound",
            "sound",
            pygame.Rect(
                self.header_rect.right - icon_size,
                self.header_rect.centery - icon_size // 2,
                icon_size,
                icon_size,
            ),
            variant="ghost",
            radius=self.fs(10),
        )
        help_button = IconButton(
            "header_help",
            "help",
            pygame.Rect(
                sound.rect.left - self.fs(8) - icon_size,
                sound.rect.top,
                icon_size,
                icon_size,
            ),
            variant="ghost",
            radius=self.fs(10),
        )
        self.header_buttons = {
            "sound": sound,
            "header_help": help_button,
        }

        # Sidebar action buttons.
        pad = self.fs(12)
        button_gap = self.fs(7)
        inner_w = sidebar_w - pad * 2
        button_w = (inner_w - button_gap * 2) // 3
        button_h = controls_h
        font_size = max(11, self.fs(12))
        self.action_buttons = {}
        for index, (key, label, icon) in enumerate(
            (
                ("undo", "Undo", "undo"),
                ("restart", "Restart", "restart"),
                ("game_menu", "Menu", "menu"),
            )
        ):
            rect = pygame.Rect(
                self.sidebar.x + pad + index * (button_w + button_gap),
                self.controls_rect.y,
                button_w,
                button_h,
            )
            self.action_buttons[key] = Button(
                key,
                label,
                rect,
                variant="secondary" if key != "game_menu" else "ghost",
                icon=icon,
                font_size=font_size,
                radius=self.fs(10),
            )
        self._preview_cache = None

    def active_buttons(self) -> dict[str, Button]:
        buttons = dict(self.header_buttons)
        buttons.update(self.action_buttons)
        return buttons

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------
    def draw(
        self,
        surface: pygame.Surface,
        game: ChessGame,
        snapshot: VisionSnapshot,
        selected: Optional[chess.Square],
        legal_targets: Set[chess.Square],
        hover_square: Optional[chess.Square],
        hover_pos: Optional[tuple[float, float]],
        mouse_down: bool,
        time_seconds: float,
        no_camera: bool,
        sound_on: bool,
    ) -> None:
        self._draw_header(
            surface, snapshot, hover_pos, mouse_down, no_camera, sound_on
        )
        self.board.draw(
            surface,
            game,
            selected=selected,
            legal_targets=legal_targets,
            hover_square=hover_square,
            cursor_active=hover_pos is not None,
            time_seconds=time_seconds,
        )
        self._draw_camera_card(
            surface, snapshot, hover_pos, time_seconds, no_camera
        )
        self._draw_turn_card(surface, game, snapshot, no_camera)
        self._draw_controls(surface, game, hover_pos, mouse_down)
        self._draw_history(surface, game, no_camera)

    # ------------------------------------------------------------------
    # Header
    # ------------------------------------------------------------------
    def _draw_header(
        self,
        surface: pygame.Surface,
        snapshot: VisionSnapshot,
        hover_pos: Optional[tuple[float, float]],
        mouse_down: bool,
        no_camera: bool,
        sound_on: bool,
    ) -> None:
        header = self.header_rect
        logo_size = int(clamp(header.height * 0.72, 34, 46))
        logo = pygame.Rect(
            header.left, header.centery - logo_size // 2, logo_size, logo_size
        )
        draw_round_rect(
            surface, logo, C["accent_soft"], self.fs(11), C["accent_dark"], 1
        )
        glyph = self.fonts.get(int(logo_size * 0.75)).render(
            "\u265e", True, C["accent"]
        )
        surface.blit(glyph, glyph.get_rect(center=logo.center))

        text_x = logo.right + self.fs(12)
        draw_text(
            surface,
            "GestureChess",
            self.fonts.get(self.fs(22), bold=True),
            C["text"],
            (text_x, header.centery - self.fs(12)),
        )
        draw_text(
            surface,
            "HAND-TRACKED CHESS",
            self.fonts.get(self.fs(8), bold=True),
            C["text_faint"],
            (text_x + 1, header.centery + self.fs(10)),
        )

        # Input-mode pill, placed to the left of the header icon buttons.
        if no_camera:
            mode_label, dot_color = "MOUSE MODE", C["gold"]
        elif snapshot.camera_status == "Starting camera...":
            mode_label, dot_color = "CONNECTING", C["text_muted"]
        elif snapshot.camera_status == "Camera unavailable":
            mode_label, dot_color = "MOUSE FALLBACK", C["danger"]
        elif snapshot.error:
            mode_label, dot_color = "MOUSE FALLBACK", C["gold"]
        else:
            mode_label, dot_color = "HAND CONTROL", C["accent"]
        pill_font = self.fonts.get(self.fs(9), bold=True)
        pill_w = max(self.fs(92), pill_font.size(mode_label)[0] + self.fs(32))
        pill_h = self.fs(26)
        first_button_x = min(b.rect.left for b in self.header_buttons.values())
        pill = pygame.Rect(
            first_button_x - self.fs(10) - pill_w,
            header.centery - pill_h // 2,
            pill_w,
            pill_h,
        )
        if pill.left > text_x + self.fs(170):
            draw_pill(
                surface,
                pill,
                mode_label,
                pill_font,
                C["text_muted"],
                (21, 29, 34),
                C["border_soft"],
                dot_color=dot_color,
            )

        self.header_buttons["sound"].icon = "sound" if sound_on else "mute"
        self._draw_buttons(
            surface,
            self.header_buttons.values(),
            hover_pos,
            mouse_down,
        )
        pygame.draw.line(
            surface,
            (33, 43, 50),
            (header.left, header.bottom + self.fs(3)),
            (header.right, header.bottom + self.fs(3)),
        )

    # ------------------------------------------------------------------
    # Camera preview
    # ------------------------------------------------------------------
    def _draw_camera_card(
        self,
        surface: pygame.Surface,
        snapshot: VisionSnapshot,
        hover_pos: Optional[tuple[float, float]],
        time_seconds: float,
        no_camera: bool,
    ) -> None:
        card = self.camera_card
        draw_panel(
            surface,
            card,
            fill=(13, 19, 23),
            border=C["border_soft"],
            radius=self.fs(16),
            shadow=True,
            shadow_alpha=60,
        )
        frame_ready = snapshot.frame_bgr is not None
        camera_failed = snapshot.camera_status == "Camera unavailable"
        if frame_ready and not no_camera:
            preview = self._get_preview(snapshot)
            if preview is not None:
                surface.blit(preview, card.topleft)
            self._draw_camera_chips(surface, snapshot, time_seconds)
            if snapshot.error:
                self._draw_vision_warning(surface, snapshot.error)
            elif not snapshot.hand_visible:
                self._draw_hand_hint(surface, snapshot)
        else:
            self._draw_camera_placeholder(
                surface, snapshot, time_seconds, no_camera, camera_failed
            )

        border_color = C["border_soft"]
        if snapshot.hand_visible:
            border_color = C["accent_soft"]
        elif camera_failed or snapshot.error:
            border_color = C["danger_dark"]
        pygame.draw.rect(
            surface, border_color, card, width=1, border_radius=self.fs(16)
        )

    def _draw_camera_chips(
        self,
        surface: pygame.Surface,
        snapshot: VisionSnapshot,
        time_seconds: float,
    ) -> None:
        card = self.camera_card
        pad = self.fs(10)
        small = self.fonts.get(self.fs(8), bold=True)
        live = pygame.Rect(card.left + pad, card.top + pad, self.fs(60), self.fs(22))
        live_dot = C["accent"] if snapshot.hand_visible else C["gold"]
        draw_pill(
            surface, live, "LIVE", small, C["text"], (15, 24, 26), None,
            dot_color=live_dot,
        )
        if snapshot.fps > 0:
            fps_text = f"{int(round(snapshot.fps))} FPS"
            fps_rect = pygame.Rect(0, 0, self.fs(56), self.fs(22))
            fps_rect.topright = (card.right - pad, card.top + pad)
            draw_pill(
                surface, fps_rect, fps_text, small, C["text_muted"],
                (15, 24, 26), None,
            )

        label, color = self._gesture_label(snapshot)
        gesture_rect = pygame.Rect(
            card.left + pad,
            card.bottom - pad - self.fs(24),
            max(self.fs(92), self.fonts.get(self.fs(9), bold=True).size(label)[0] + self.fs(30)),
            self.fs(24),
        )
        draw_pill(
            surface, gesture_rect, label, self.fonts.get(self.fs(9), bold=True),
            C["text"], (13, 21, 24), C["border_soft"], dot_color=color,
        )
        if snapshot.handedness:
            hand = snapshot.handedness.upper() + " HAND"
            draw_text_alpha(
                surface,
                hand,
                self.fonts.get(self.fs(8), bold=True),
                C["text_muted"],
                (card.right - pad, card.bottom - pad - self.fs(12)),
                190,
                anchor="midright",
            )

    def _draw_hand_hint(
        self, surface: pygame.Surface, snapshot: VisionSnapshot
    ) -> None:
        card = self.camera_card
        text = (
            "Hand lost - show it again"
            if snapshot.hand_missing_seconds > HAND_LOST_SECONDS
            else "Show your hand"
        )
        font = self.fonts.get(self.fs(10), bold=True)
        rect = pygame.Rect(0, 0, font.size(text)[0] + self.fs(28), self.fs(26))
        rect.center = (card.centerx, card.centery)
        draw_pill(
            surface,
            rect,
            text,
            font,
            C["text_muted"],
            (14, 21, 24),
            C["border_soft"],
            dot_color=C["text_faint"],
        )

    def _draw_vision_warning(
        self, surface: pygame.Surface, error: str
    ) -> None:
        card = self.camera_card
        font = self.fonts.get(self.fs(9), bold=True)
        rect = pygame.Rect(
            card.left + self.fs(10),
            card.centery - self.fs(15),
            card.width - self.fs(20),
            self.fs(30),
        )
        draw_round_rect(surface, rect, (38, 28, 24), self.fs(8), C["gold"], 1)
        draw_text(
            surface,
            "Hand tracking unavailable - mouse mode active",
            font,
            C["gold"],
            rect.center,
            anchor="center",
        )

    def _draw_camera_placeholder(
        self,
        surface: pygame.Surface,
        snapshot: VisionSnapshot,
        time_seconds: float,
        no_camera: bool,
        camera_failed: bool,
    ) -> None:
        card = self.camera_card
        center_x = card.centerx
        icon_y = card.centery - self.fs(36)
        pygame.draw.circle(surface, (24, 33, 38), (center_x, icon_y), self.fs(27))
        draw_icon(
            surface, "camera", (center_x, icon_y), self.fs(24), C["text_muted"]
        )
        if no_camera:
            title = "Mouse mode"
            detail = "Gesture camera is disabled."
        elif camera_failed:
            title = "Camera unavailable"
            detail = "Mouse controls are active."
        else:
            title = "Starting camera..."
            detail = "Allow camera access if prompted."
            angle = int(time_seconds * 240) % 360
            spinner = pygame.Rect(0, 0, self.fs(26), self.fs(26))
            spinner.center = (center_x, card.bottom - self.fs(28))
            pygame.draw.arc(
                surface,
                C["accent"],
                spinner,
                np.radians(angle),
                np.radians(angle + 250),
                2,
            )
        draw_text(
            surface,
            title,
            self.fonts.get(self.fs(15), bold=True),
            C["text"],
            (center_x, card.centery + self.fs(8)),
            anchor="midtop",
        )
        if camera_failed and snapshot.error:
            detail = snapshot.error
        draw_wrapped_text(
            surface,
            detail,
            self.fonts.get(self.fs(10)),
            C["text_muted"],
            pygame.Rect(
                card.left + self.fs(20),
                card.centery + self.fs(32),
                card.width - self.fs(40),
                card.height - (card.centery - card.top) - self.fs(30),
            ),
            line_gap=2,
            align="center",
        )

    def _get_preview(self, snapshot: VisionSnapshot) -> Optional[pygame.Surface]:
        frame = snapshot.frame_bgr
        if frame is None:
            return None
        key = (snapshot.frame_id, self.camera_card.width, self.camera_card.height)
        if self._preview_cache is not None and self._preview_cache[0] == key:
            return self._preview_cache[1]
        try:
            rgb = np.ascontiguousarray(frame[:, :, ::-1])
            raw = pygame.image.frombuffer(
                rgb.tobytes(), (frame.shape[1], frame.shape[0]), "RGB"
            ).copy()
            scaled = self._cover_scale(
                raw, (self.camera_card.width, self.camera_card.height)
            )
            clipped = self._rounded_clip(scaled, self.fs(16))
            self._preview_cache = (key, clipped)
            return clipped
        except Exception:
            return None

    @staticmethod
    def _cover_scale(image: pygame.Surface, size: tuple[int, int]) -> pygame.Surface:
        target_w, target_h = size
        scale = max(target_w / image.get_width(), target_h / image.get_height())
        scaled = pygame.transform.smoothscale(
            image,
            (
                max(target_w, int(image.get_width() * scale)),
                max(target_h, int(image.get_height() * scale)),
            ),
        )
        x = (scaled.get_width() - target_w) // 2
        y = (scaled.get_height() - target_h) // 2
        return scaled.subsurface((x, y, target_w, target_h)).copy()

    @staticmethod
    def _rounded_clip(image: pygame.Surface, radius: int) -> pygame.Surface:
        mask = pygame.Surface(image.get_size(), pygame.SRCALPHA)
        pygame.draw.rect(
            mask,
            (255, 255, 255, 255),
            mask.get_rect(),
            border_radius=radius,
        )
        image = image.convert_alpha()
        image.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        return image

    @staticmethod
    def _gesture_label(
        snapshot: VisionSnapshot,
    ) -> tuple[str, tuple[int, int, int]]:
        if not snapshot.hand_visible:
            return "NO HAND", C["text_faint"]
        if snapshot.raw_gesture == Gesture.PINCH:
            return "PINCH", C["gold"]
        if snapshot.gesture == Gesture.OPEN_PALM:
            return "OPEN PALM", (150, 190, 255)
        if snapshot.gesture == Gesture.FIST:
            return "CLOSED FIST", C["danger"]
        if snapshot.gesture == Gesture.POINT:
            return "POINTING", C["accent"]
        return "HAND DETECTED", C["text_muted"]

    # ------------------------------------------------------------------
    # Turn card
    # ------------------------------------------------------------------
    def _draw_turn_card(
        self,
        surface: pygame.Surface,
        game: ChessGame,
        snapshot: VisionSnapshot,
        no_camera: bool,
    ) -> None:
        card = self.turn_card
        draw_panel(
            surface,
            card,
            fill=C["panel"],
            border=C["border_soft"],
            radius=self.fs(14),
            shadow=False,
        )
        pad = self.fs(14)
        king_size = min(self.fs(45), card.height - self.fs(12))
        king_piece = chess.Piece(chess.KING, game.turn)
        self.pieces.draw(
            surface,
            king_piece,
            (card.left + pad + king_size // 2, card.centery),
            king_size,
        )
        text_x = card.left + pad + king_size + self.fs(10)
        if game.is_game_over:
            title = "GAME OVER"
            subtitle = game.outcome_title
        else:
            title = f"{game.turn_name.upper()} TO MOVE"
            if game.is_check:
                subtitle = "Check - protect your king"
            elif game.last_san:
                subtitle = f"Last move {game.last_san}"
            else:
                subtitle = "Local two-player game"
        draw_text(
            surface,
            title,
            self.fonts.get(self.fs(14), bold=True),
            C["text"],
            (text_x, card.centery - self.fs(14)),
        )
        draw_text(
            surface,
            subtitle,
            self.fonts.get(self.fs(10)),
            C["text_muted"],
            (text_x, card.centery + self.fs(4)),
        )
        chip_text = (
            "CHECK"
            if game.is_check and not game.is_game_over
            else (game.result or f"MOVE {game.board.fullmove_number}")
        )
        chip_color = (
            C["danger"]
            if game.is_check and not game.is_game_over
            else C["text_faint"]
        )
        chip_font = self.fonts.get(self.fs(8), bold=True)
        chip_w = chip_font.size(chip_text)[0] + self.fs(18)
        chip = pygame.Rect(0, 0, chip_w, self.fs(22))
        chip.topright = (card.right - pad, card.top + pad)
        if chip.left > text_x + self.fs(50):
            draw_pill(
                surface,
                chip,
                chip_text,
                chip_font,
                chip_color,
                (20, 28, 33),
                C["border_soft"],
            )

    # ------------------------------------------------------------------
    # Controls and history
    # ------------------------------------------------------------------
    def _draw_controls(
        self,
        surface: pygame.Surface,
        game: ChessGame,
        hover_pos: Optional[tuple[float, float]],
        mouse_down: bool,
    ) -> None:
        self.action_buttons["undo"].enabled = game.can_undo
        self._draw_buttons(
            surface, self.action_buttons.values(), hover_pos, mouse_down
        )

    def _draw_history(
        self, surface: pygame.Surface, game: ChessGame, no_camera: bool
    ) -> None:
        card = self.history_card
        if card.height < 60:
            return
        draw_panel(
            surface,
            card,
            fill=C["panel"],
            border=C["border_soft"],
            radius=self.fs(14),
            shadow=False,
        )
        pad = self.fs(14)
        draw_text(
            surface,
            "MOVE HISTORY",
            self.fonts.get(self.fs(9), bold=True),
            C["accent"],
            (card.left + pad, card.top + pad),
        )
        count_text = f"{game.move_count} plies"
        draw_text(
            surface,
            count_text,
            self.fonts.get(self.fs(8)),
            C["text_faint"],
            (card.right - pad, card.top + pad + 1),
            anchor="topright",
        )
        header_y = card.top + pad + self.fs(22)
        pygame.draw.line(
            surface,
            C["border_soft"],
            (card.left + pad, header_y),
            (card.right - pad, header_y),
        )
        col_y = header_y + self.fs(5)
        number_x = card.left + pad
        white_x = card.left + pad + self.fs(30)
        black_x = card.left + self.fs(64) + (card.width - self.fs(78)) // 2
        col_font = self.fonts.get(self.fs(8), bold=True)
        draw_text(surface, "#", col_font, C["text_faint"], (number_x, col_y))
        draw_text(surface, "WHITE", col_font, C["text_faint"], (white_x, col_y))
        draw_text(surface, "BLACK", col_font, C["text_faint"], (black_x, col_y))

        pairs = game.history_pairs()
        row_font = self.fonts.get(self.fs(11))
        row_h = self.fs(22)
        list_top = col_y + self.fs(16)
        max_rows = max(1, int((card.bottom - pad - list_top) // row_h))
        visible = pairs[-max_rows:]
        if not pairs:
            center_y = list_top + (card.bottom - pad - list_top) // 2
            draw_text(
                surface,
                "No moves yet",
                self.fonts.get(self.fs(12), bold=True),
                C["text_muted"],
                (card.centerx, center_y - self.fs(7)),
                anchor="midtop",
            )
            draw_text(
                surface,
                "Pinch or click a piece to begin",
                self.fonts.get(self.fs(9)),
                C["text_faint"],
                (card.centerx, center_y + self.fs(13)),
                anchor="midtop",
            )
            return

        clip = pygame.Rect(
            card.left + pad,
            list_top,
            card.width - pad * 2,
            card.bottom - pad - list_top,
        )
        previous_clip = surface.get_clip()
        surface.set_clip(clip)
        for row_index, (number, white_san, black_san) in enumerate(visible):
            y = list_top + row_index * row_h
            is_latest = row_index == len(visible) - 1
            if is_latest:
                draw_alpha_rect(
                    surface,
                    pygame.Rect(card.left + self.fs(7), y - self.fs(2), card.width - self.fs(14), row_h),
                    C["accent"],
                    16,
                    radius=self.fs(5),
                )
            color = C["text"] if is_latest else (190, 201, 205)
            draw_text(
                surface, f"{number}.", self.fonts.get(self.fs(9)),
                C["text_faint"], (number_x, y),
            )
            draw_text(surface, white_san, row_font, color, (white_x, y))
            if black_san:
                draw_text(surface, black_san, row_font, color, (black_x, y))
        surface.set_clip(previous_clip)

        if len(pairs) > max_rows:
            draw_text(
                surface,
                "Older moves hidden",
                self.fonts.get(self.fs(8)),
                C["text_faint"],
                (card.right - pad, card.bottom - pad),
                anchor="bottomright",
            )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _draw_buttons(
        self,
        surface: pygame.Surface,
        buttons,
        hover_pos: Optional[tuple[float, float]],
        mouse_down: bool,
    ) -> None:
        for button in buttons:
            hovered = button.contains(hover_pos)
            button.draw(
                surface,
                self.fonts,
                hovered=hovered,
                pressed=mouse_down and hovered,
            )
