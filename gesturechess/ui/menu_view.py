"""Main menu layout and drawing."""

from __future__ import annotations

from typing import Optional

import chess
import pygame

from ..game.chess_engine import ChessGame
from .board_view import BoardView
from .pieces import PieceRenderer
from .theme import (
    C,
    Fonts,
    clamp,
    draw_pill,
    draw_round_rect,
    draw_text,
    make_radial_glow,
    pulse,
    wrap_text,
)
from .widgets import Button, draw_icon


class MenuView:
    """The landing screen with a playable-looking board preview."""

    def __init__(self, fonts: Fonts, pieces: PieceRenderer) -> None:
        self.fonts = fonts
        self.pieces = pieces
        self.board_view = BoardView(pieces, fonts)
        self.window = pygame.Rect(0, 0, 0, 0)
        self.scale = 1.0
        self.buttons: dict[str, Button] = {}
        self.header_rect = pygame.Rect(0, 0, 0, 0)
        self.board_outer = pygame.Rect(0, 0, 0, 0)
        self.legend_rect = pygame.Rect(0, 0, 0, 0)
        self.eyebrow_rect = pygame.Rect(0, 0, 0, 0)
        self.title_pos = (0, 0)
        self.title_size = 60
        self.subtitle_rect = pygame.Rect(0, 0, 0, 0)
        self.subtitle_lines: list[str] = []
        self.content_x = 0
        self.content_w = 0
        self.footer_hint = ""
        self._board_glow: Optional[pygame.Surface] = None

        self.sample_game = self._make_sample_game()
        self.menu_selected = chess.F3
        self.menu_targets = self.sample_game.legal_targets(chess.F3)

    def fs(self, size: float) -> int:
        return max(9, int(round(size * self.scale)))

    @staticmethod
    def _make_sample_game() -> ChessGame:
        game = ChessGame()
        moves = [
            "e2e4",
            "e7e5",
            "g1f3",
            "b8c6",
            "f1c4",
            "f8c5",
            "d2d3",
            "g8f6",
            "b1c3",
            "d7d6",
            "c1g5",
            "h7h6",
        ]
        for uci in moves:
            move = chess.Move.from_uci(uci)
            game.attempt_move(move.from_square, move.to_square)
        return game

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------
    def layout(self, window: pygame.Rect) -> None:
        self.window = pygame.Rect(window)
        w, h = window.width, window.height
        self.scale = clamp(min(w / 1440, h / 900), 0.8, 1.12)
        margin = int(clamp(w * 0.055, 36, 86))
        header_h = int(clamp(h * 0.075, 48, 64))
        self.header_rect = pygame.Rect(
            margin, int(clamp(h * 0.045, 22, 44)), w - margin * 2, header_h
        )

        board_size = int(min(h * 0.55, w * 0.34, 540))
        board_x = w - margin - board_size
        board_y = int((h - board_size) / 2 + h * 0.012)
        self.board_outer = pygame.Rect(board_x, board_y, board_size, board_size)
        self.board_view.set_outer_rect(self.board_outer)

        self.legend_rect = pygame.Rect(
            board_x, self.board_outer.bottom + self.fs(12), board_size, self.fs(40)
        )
        glow_radius = int(board_size * 0.82)
        self._board_glow = make_radial_glow(glow_radius, C["accent"], 62)

        self.content_x = margin
        max_content_w = max(280, board_x - margin - self.fs(46))
        self.content_w = min(max_content_w, self.fs(540))
        title_size = int(clamp(h * 0.082, 46, 78))
        self.title_size = title_size
        subtitle_font = self.fonts.get(self.fs(15))
        subtitle = (
            "Play a full game of chess with nothing but hand gestures. "
            "Point, pinch, and let the board do the rest."
        )
        self.subtitle_lines = wrap_text(subtitle, subtitle_font, self.content_w)

        eyebrow_h = self.fs(28)
        title_line = int(title_size * 1.0)
        title_block = title_line * 2
        subtitle_h = len(self.subtitle_lines) * (subtitle_font.get_linesize() + self.fs(4))
        button_h = self.fs(52)
        row_h = self.fs(44)
        gap = self.fs(12)
        total_h = (
            eyebrow_h
            + self.fs(14)
            + title_block
            + self.fs(12)
            + subtitle_h
            + self.fs(26)
            + button_h
            + gap
            + row_h
            + self.fs(18)
            + self.fs(16)
        )
        start_y = max(
            self.header_rect.bottom + self.fs(34),
            (h - total_h) // 2 + self.fs(4),
        )

        self.eyebrow_rect = pygame.Rect(
            self.content_x, start_y, self.fs(168), eyebrow_h
        )
        self.title_pos = (
            self.content_x,
            self.eyebrow_rect.bottom + self.fs(12),
        )
        subtitle_top = self.title_pos[1] + title_block + self.fs(10)
        self.subtitle_rect = pygame.Rect(
            self.content_x, subtitle_top, self.content_w, subtitle_h
        )
        buttons_top = self.subtitle_rect.bottom + self.fs(24)
        primary_w = min(self.content_w, self.fs(360))
        self.buttons = {
            "play": Button(
                "play",
                "Play Game",
                pygame.Rect(self.content_x, buttons_top, primary_w, button_h),
                variant="primary",
                icon="play",
                radius=self.fs(13),
            ),
            "menu_help": Button(
                "menu_help",
                "How to Play",
                pygame.Rect(
                    self.content_x,
                    buttons_top + button_h + gap,
                    (primary_w - gap) // 2,
                    row_h,
                ),
                variant="secondary",
                icon="help",
                radius=self.fs(11),
            ),
            "quit": Button(
                "quit",
                "Exit",
                pygame.Rect(
                    self.content_x + (primary_w - gap) // 2 + gap,
                    buttons_top + button_h + gap,
                    primary_w - (primary_w - gap) // 2 - gap,
                    row_h,
                ),
                variant="ghost",
                icon="exit",
                radius=self.fs(11),
            ),
        }
        self.info_y = buttons_top + button_h + gap + row_h + self.fs(18)
        self.footer_hint = "ENTER Play   H Guide   ESC Quit"

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------
    def draw(
        self,
        surface: pygame.Surface,
        time_seconds: float,
        hover_pos: Optional[tuple[float, float]],
        mouse_down: bool,
    ) -> None:
        self._draw_header(surface)
        self._draw_content(surface)
        self._draw_board_preview(surface, time_seconds)
        self._draw_buttons(surface, hover_pos, mouse_down)
        self._draw_footer(surface)

    def _draw_header(self, surface: pygame.Surface) -> None:
        header = self.header_rect
        logo_size = int(clamp(header.height * 0.78, 36, 48))
        logo = pygame.Rect(
            header.left, header.centery - logo_size // 2, logo_size, logo_size
        )
        draw_round_rect(
            surface, logo, C["accent_soft"], self.fs(12), C["accent_dark"], 1
        )
        glyph = self.fonts.get(int(logo_size * 0.75)).render(
            "\u265e", True, C["accent"]
        )
        surface.blit(glyph, glyph.get_rect(center=logo.center))
        draw_text(
            surface,
            "GestureChess",
            self.fonts.get(self.fs(23), bold=True),
            C["text"],
            (logo.right + self.fs(12), header.centery - self.fs(12)),
        )
        draw_text(
            surface,
            "HAND-TRACKED CHESS",
            self.fonts.get(self.fs(8), bold=True),
            C["text_faint"],
            (logo.right + self.fs(13), header.centery + self.fs(10)),
        )
        badge = pygame.Rect(0, 0, self.fs(190), self.fs(28))
        badge.topright = (header.right, header.centery - badge.height // 2)
        draw_pill(
            surface,
            badge,
            "OPENCV + MEDIAPIPE",
            self.fonts.get(self.fs(8), bold=True),
            C["text_muted"],
            (20, 28, 33),
            C["border_soft"],
            dot_color=C["accent"],
        )

    def _draw_content(self, surface: pygame.Surface) -> None:
        eyebrow = self.eyebrow_rect
        draw_round_rect(
            surface, eyebrow, (24, 42, 42), eyebrow.height // 2, C["accent_soft"], 1
        )
        pygame.draw.circle(
            surface, C["accent"], (eyebrow.left + self.fs(13), eyebrow.centery), 4
        )
        draw_text(
            surface,
            "COMPUTER VISION CHESS",
            self.fonts.get(self.fs(9), bold=True),
            C["accent"],
            (eyebrow.left + self.fs(24), eyebrow.centery),
            anchor="midleft",
        )

        title_font = self.fonts.get(self.title_size, bold=True)
        draw_text(
            surface,
            "Make your",
            title_font,
            C["text"],
            self.title_pos,
        )
        draw_text(
            surface,
            "move.",
            title_font,
            C["accent"],
            (self.title_pos[0], self.title_pos[1] + int(self.title_size * 1.0)),
        )

        subtitle_font = self.fonts.get(self.fs(15))
        y = self.subtitle_rect.y
        for line in self.subtitle_lines:
            draw_text(
                surface,
                line,
                subtitle_font,
                C["text_muted"],
                (self.subtitle_rect.x, y),
            )
            y += subtitle_font.get_linesize() + self.fs(4)

        # A subtle line and fallback note under the primary actions.
        line_y = self.info_y + self.fs(3)
        pygame.draw.line(
            surface,
            C["border_soft"],
            (self.content_x, line_y),
            (self.content_x + self.content_w, line_y),
        )
        draw_icon(
            surface,
            "camera",
            (self.content_x + self.fs(8), self.info_y + self.fs(20)),
            self.fs(14),
            C["text_faint"],
        )
        draw_text(
            surface,
            "Webcam gestures  -  mouse fallback built in",
            self.fonts.get(self.fs(10)),
            C["text_faint"],
            (self.content_x + self.fs(21), self.info_y + self.fs(14)),
        )

    def _draw_board_preview(
        self, surface: pygame.Surface, time_seconds: float
    ) -> None:
        if self._board_glow is not None:
            self._board_glow.set_alpha(
                int(120 + 45 * pulse(time_seconds, 1.4))
            )
            surface.blit(
                self._board_glow,
                (
                    self.board_outer.centerx - self._board_glow.get_width() // 2,
                    self.board_outer.centery - self._board_glow.get_height() // 2,
                ),
            )

        self.board_view.draw(
            surface,
            self.sample_game,
            selected=self.menu_selected,
            legal_targets=self.menu_targets,
            hover_square=None,
            cursor_active=False,
            time_seconds=time_seconds,
        )

        # Floating badge above the board.
        badge_font = self.fonts.get(self.fs(8), bold=True)
        badge_label = "LIVE HAND TRACKING"
        badge_width = max(
            self.fs(152), badge_font.size(badge_label)[0] + self.fs(38)
        )
        badge = pygame.Rect(0, 0, badge_width, self.fs(26))
        badge.midbottom = (
            self.board_outer.centerx,
            self.board_outer.top - self.fs(5),
        )
        draw_pill(
            surface,
            badge,
            badge_label,
            badge_font,
            C["text"],
            (17, 25, 29),
            C["border"],
            dot_color=C["accent"],
        )

        # Virtual gesture cursor hovering over the e5 capture target.
        cursor = self.board_view.square_center(chess.E5)
        from .theme import draw_gesture_cursor

        draw_gesture_cursor(
            surface,
            cursor,
            active=True,
            pinching=False,
            progress=0.7,
            time_seconds=time_seconds,
        )
        callout_font = self.fonts.get(self.fs(9), bold=True)
        callout = pygame.Rect(
            0, 0, callout_font.size("PINCH TO MOVE")[0] + self.fs(26), self.fs(26)
        )
        callout.midleft = (
            cursor[0] + self.fs(32),
            cursor[1] - self.fs(36),
        )
        callout.clamp_ip(self.window.inflate(-self.fs(20), -self.fs(20)))
        draw_round_rect(
            surface, callout, (17, 25, 29), callout.height // 2, C["accent_soft"], 1
        )
        draw_text(
            surface,
            "PINCH TO MOVE",
            callout_font,
            C["accent"],
            callout.center,
            anchor="center",
        )

        self._draw_legend(surface)

    def _draw_legend(self, surface: pygame.Surface) -> None:
        rect = self.legend_rect
        draw_round_rect(
            surface, rect, (18, 25, 29), self.fs(11), C["border_soft"], 1
        )
        labels = [
            ("Point", C["accent"]),
            ("Pinch", C["gold"]),
            ("Palm", (150, 190, 255)),
            ("Fist", C["danger"]),
        ]
        col_w = rect.width // 4
        font = self.fonts.get(self.fs(9), bold=True)
        for index, (label, color) in enumerate(labels):
            center_x = rect.left + col_w * index + col_w // 2
            pygame.draw.circle(
                surface, color, (center_x - font.size(label)[0] // 2 - self.fs(8), rect.centery), 3
            )
            draw_text(
                surface,
                label,
                font,
                C["text_muted"],
                (center_x + self.fs(4), rect.centery),
                anchor="midleft",
            )
            if index < 3:
                pygame.draw.line(
                    surface,
                    C["border_soft"],
                    (rect.left + col_w * (index + 1), rect.top + self.fs(9)),
                    (rect.left + col_w * (index + 1), rect.bottom - self.fs(9)),
                )

    def _draw_buttons(
        self,
        surface: pygame.Surface,
        hover_pos: Optional[tuple[float, float]],
        mouse_down: bool,
    ) -> None:
        for button in self.buttons.values():
            hovered = button.contains(hover_pos)
            button.draw(
                surface,
                self.fonts,
                hovered=hovered,
                pressed=mouse_down and hovered,
            )

    def _draw_footer(self, surface: pygame.Surface) -> None:
        margin = int(clamp(self.window.width * 0.055, 36, 86))
        y = self.window.height - self.fs(26)
        draw_text(
            surface,
            "LOCAL TWO-PLAYER  -  FULL CHESS RULES",
            self.fonts.get(self.fs(8), bold=True),
            C["text_faint"],
            (margin, y),
        )
        draw_text(
            surface,
            self.footer_hint,
            self.fonts.get(self.fs(9)),
            C["text_faint"],
            (self.window.width - margin, y),
            anchor="topright",
        )
