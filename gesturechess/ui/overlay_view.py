"""Modal overlays: help, pause, promotion and game over."""

from __future__ import annotations

from typing import Optional

import chess
import pygame

from ..game.chess_engine import ChessGame
from .pieces import PieceRenderer
from .state import Overlay, PendingPromotion
from .theme import (
    C,
    Fonts,
    clamp,
    draw_panel,
    draw_pill,
    draw_round_rect,
    draw_text,
    draw_text_alpha,
    draw_wrapped_text,
)
from .widgets import Button, IconButton


class OverlayView:
    """Owns modal layout, buttons and drawing."""

    def __init__(self, fonts: Fonts, pieces: PieceRenderer) -> None:
        self.fonts = fonts
        self.pieces = pieces
        self.window = pygame.Rect(0, 0, 0, 0)
        self.scale = 1.0

        self.help_card = pygame.Rect(0, 0, 0, 0)
        self.help_buttons: dict[str, Button] = {}
        self.pause_card = pygame.Rect(0, 0, 0, 0)
        self.pause_buttons: dict[str, Button] = {}
        self.gameover_card = pygame.Rect(0, 0, 0, 0)
        self.gameover_buttons: dict[str, Button] = {}
        self.promotion_card = pygame.Rect(0, 0, 0, 0)
        self.promotion_buttons: dict[str, Button] = {}
        self.promotion_choices: dict[str, pygame.Rect] = {}

    def fs(self, size: float) -> int:
        return max(9, int(round(size * self.scale)))

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------
    def layout(self, window: pygame.Rect) -> None:
        self.window = pygame.Rect(window)
        self.scale = clamp(
            min(window.width / 1440, window.height / 900), 0.78, 1.12
        )
        self._layout_help()
        self._layout_pause()
        self._layout_game_over()
        self._layout_promotion()

    def _center_card(self, max_w: int, max_h: int) -> pygame.Rect:
        width = min(self.window.width - self.fs(64), max_w)
        height = min(self.window.height - self.fs(48), max_h)
        return pygame.Rect(0, 0, width, height).move(
            self.window.centerx - width // 2,
            self.window.centery - height // 2,
        )

    def _layout_help(self) -> None:
        pad = self.fs(26)
        height = (
            pad * 2
            + self.fs(112)
            + self.fs(78) * 2
            + self.fs(10)
            + self.fs(12)
            + self.fs(62)
            + self.fs(42)
            + self.fs(12)
        )
        card = self._center_card(820, height)
        self.help_card = card
        close_size = self.fs(34)
        close_x = IconButton(
            "help_x",
            "close",
            pygame.Rect(
                card.right - pad - close_size, card.top + pad, close_size, close_size
            ),
            variant="ghost",
            radius=self.fs(9),
        )
        close = Button(
            "help_close",
            "Got it",
            pygame.Rect(
                card.centerx - self.fs(72),
                card.bottom - pad - self.fs(42),
                self.fs(144),
                self.fs(42),
            ),
            variant="primary",
        )
        self.help_buttons = {"help_x": close_x, "help_close": close}

    def _layout_pause(self) -> None:
        card = self._center_card(470, self.fs(340))
        self.pause_card = card
        pad = self.fs(26)
        close_size = self.fs(34)
        close_x = IconButton(
            "pause_close",
            "close",
            pygame.Rect(
                card.right - pad - close_size, card.top + pad, close_size, close_size
            ),
            variant="ghost",
            radius=self.fs(9),
        )
        button_w = card.width - pad * 2
        resume = Button(
            "pause_resume",
            "Resume",
            pygame.Rect(card.left + pad, card.bottom - pad - self.fs(100), button_w, self.fs(46)),
            variant="primary",
            icon="play",
        )
        row_w = (button_w - self.fs(10)) // 2
        restart = Button(
            "pause_restart",
            "Restart",
            pygame.Rect(
                card.left + pad,
                card.bottom - pad - self.fs(46),
                row_w,
                self.fs(46),
            ),
            variant="secondary",
            icon="restart",
        )
        menu = Button(
            "pause_menu",
            "Main Menu",
            pygame.Rect(
                card.left + pad + row_w + self.fs(10),
                card.bottom - pad - self.fs(46),
                button_w - row_w - self.fs(10),
                self.fs(46),
            ),
            variant="ghost",
            icon="menu",
        )
        self.pause_buttons = {
            "pause_close": close_x,
            "pause_resume": resume,
            "pause_restart": restart,
            "pause_menu": menu,
        }

    def _layout_game_over(self) -> None:
        card = self._center_card(540, self.fs(400))
        self.gameover_card = card
        pad = self.fs(26)
        close_size = self.fs(34)
        close_x = IconButton(
            "gameover_close",
            "close",
            pygame.Rect(
                card.right - pad - close_size, card.top + pad, close_size, close_size
            ),
            variant="ghost",
            radius=self.fs(9),
        )
        button_w = card.width - pad * 2
        again = Button(
            "again",
            "Play Again",
            pygame.Rect(
                card.left + pad,
                card.bottom - pad - self.fs(100),
                button_w,
                self.fs(46),
            ),
            variant="primary",
            icon="restart",
        )
        row_w = (button_w - self.fs(10)) // 2
        undo = Button(
            "undo_over",
            "Undo Move",
            pygame.Rect(
                card.left + pad,
                card.bottom - pad - self.fs(46),
                row_w,
                self.fs(46),
            ),
            variant="secondary",
            icon="undo",
        )
        menu = Button(
            "gameover_menu",
            "Main Menu",
            pygame.Rect(
                card.left + pad + row_w + self.fs(10),
                card.bottom - pad - self.fs(46),
                button_w - row_w - self.fs(10),
                self.fs(46),
            ),
            variant="ghost",
            icon="menu",
        )
        self.gameover_buttons = {
            "gameover_close": close_x,
            "again": again,
            "undo_over": undo,
            "gameover_menu": menu,
        }

    def _layout_promotion(self) -> None:
        card = self._center_card(590, self.fs(380))
        self.promotion_card = card
        pad = self.fs(26)
        close_size = self.fs(34)
        close_x = IconButton(
            "promotion_close",
            "close",
            pygame.Rect(
                card.right - pad - close_size, card.top + pad, close_size, close_size
            ),
            variant="ghost",
            radius=self.fs(9),
        )
        gap = self.fs(10)
        top = card.top + self.fs(126)
        height = self.fs(146)
        inner_w = card.width - pad * 2
        choice_w = (inner_w - gap * 3) // 4
        self.promotion_choices = {}
        for index, key in enumerate(("q", "r", "b", "n")):
            self.promotion_choices[key] = pygame.Rect(
                card.left + pad + index * (choice_w + gap),
                top,
                choice_w,
                height,
            )
        cancel = Button(
            "promotion_cancel",
            "Cancel",
            pygame.Rect(
                card.right - pad - self.fs(116),
                card.bottom - pad - self.fs(40),
                self.fs(116),
                self.fs(40),
            ),
            variant="secondary",
            icon="chevron_left",
        )
        self.promotion_buttons = {
            "promotion_close": close_x,
            "promotion_cancel": cancel,
        }

    # ------------------------------------------------------------------
    # Interaction
    # ------------------------------------------------------------------
    def active_buttons(self, overlay: Overlay) -> dict[str, Button]:
        if overlay == Overlay.HELP:
            return self.help_buttons
        if overlay == Overlay.PAUSE:
            return self.pause_buttons
        if overlay == Overlay.GAME_OVER:
            return self.gameover_buttons
        if overlay == Overlay.PROMOTION:
            return self.promotion_buttons
        return {}

    def promotion_choice_at(self, pos: Optional[tuple[float, float]]) -> Optional[str]:
        if pos is None:
            return None
        for key, rect in self.promotion_choices.items():
            if rect.collidepoint(pos):
                return key
        return None

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------
    def draw_help(
        self,
        surface: pygame.Surface,
        hover_pos: Optional[tuple[float, float]],
        mouse_down: bool,
    ) -> None:
        card = self.help_card
        draw_panel(
            surface, card, fill=(21, 28, 34), border=C["border"], radius=20,
            shadow=True, shadow_alpha=130,
        )
        pad = self.fs(26)
        draw_text(
            surface,
            "GESTURE GUIDE",
            self.fonts.get(self.fs(11), bold=True),
            C["accent"],
            (card.left + pad, card.top + pad + self.fs(2)),
        )
        draw_text(
            surface,
            "Play chess with your hands.",
            self.fonts.get(self.fs(30), bold=True),
            C["text"],
            (card.left + pad, card.top + pad + self.fs(22)),
        )
        subtitle = (
            "Your index finger is the cursor and a pinch is a click. "
            "Mouse and keyboard controls are always available too."
        )
        subtitle_font = self.fonts.get(self.fs(14))
        draw_wrapped_text(
            surface,
            subtitle,
            subtitle_font,
            C["text_muted"],
            pygame.Rect(
                card.left + pad,
                card.top + pad + self.fs(64),
                card.width - pad * 2,
                self.fs(44),
            ),
            line_gap=self.fs(4),
        )

        gesture_data = [
            ("01", "Point", "Move the cursor over the board or any button.", C["accent"]),
            ("02", "Pinch", "Select a piece, then pinch a highlighted square.", C["gold"]),
            ("03", "Open palm", "Clear the current selection or close a dialog.", (150, 190, 255)),
            ("04", "Closed fist", "Pause the game. Make a fist again to resume.", C["danger"]),
        ]
        gap = self.fs(10)
        top = card.top + pad + self.fs(112)
        grid_h = self.fs(78)
        col_w = (card.width - pad * 2 - gap) // 2
        for index, (number, title, description, color) in enumerate(gesture_data):
            col = index % 2
            row = index // 2
            rect = pygame.Rect(
                card.left + pad + col * (col_w + gap),
                top + row * (grid_h + gap),
                col_w,
                grid_h,
            )
            draw_round_rect(surface, rect, C["panel_alt"], self.fs(11), C["border_soft"], 1)
            badge_center = (rect.left + self.fs(24), rect.centery)
            pygame.draw.circle(surface, C["accent_soft"], badge_center, self.fs(14))
            draw_text(
                surface, number, self.fonts.get(self.fs(9), bold=True), color,
                badge_center, anchor="center",
            )
            draw_text(
                surface, title, self.fonts.get(self.fs(14), bold=True), C["text"],
                (rect.left + self.fs(45), rect.top + self.fs(13)),
            )
            draw_wrapped_text(
                surface,
                description,
                self.fonts.get(self.fs(11)),
                C["text_muted"],
                pygame.Rect(
                    rect.left + self.fs(45),
                    rect.top + self.fs(32),
                    rect.width - self.fs(55),
                    rect.height - self.fs(36),
                ),
                line_gap=self.fs(1),
            )

        tips_top = top + grid_h * 2 + gap + self.fs(12)
        tips = pygame.Rect(
            card.left + pad, tips_top, card.width - pad * 2, self.fs(62)
        )
        draw_round_rect(
            surface, tips, (27, 38, 40), self.fs(10), C["accent_soft"], 1
        )
        draw_text(
            surface, "TIPS", self.fonts.get(self.fs(10), bold=True), C["accent"],
            (tips.left + self.fs(14), tips.top + self.fs(10)),
        )
        draw_wrapped_text(
            surface,
            "Keep your hand 40-70 cm from the camera in even light. "
            "Hold each gesture for a split second. Mouse fallback is always on.",
            self.fonts.get(self.fs(11)),
            C["text_muted"],
            pygame.Rect(
                tips.left + self.fs(14),
                tips.top + self.fs(25),
                tips.width - self.fs(28),
                tips.height - self.fs(28),
            ),
            line_gap=self.fs(1),
        )
        shortcuts = "U Undo   R Restart   M Mute   Esc Pause"
        draw_text(
            surface,
            shortcuts,
            self.fonts.get(self.fs(10)),
            C["text_faint"],
            (card.left + pad, card.bottom - pad - self.fs(30)),
        )
        self._draw_buttons(surface, self.help_buttons, hover_pos, mouse_down)

    def draw_pause(
        self,
        surface: pygame.Surface,
        hover_pos: Optional[tuple[float, float]],
        mouse_down: bool,
    ) -> None:
        card = self.pause_card
        draw_panel(
            surface, card, fill=(21, 28, 34), border=C["border"], radius=20,
            shadow=True, shadow_alpha=130,
        )
        pad = self.fs(26)
        center_x = card.centerx
        icon_y = card.top + pad + self.fs(28)
        pygame.draw.circle(surface, C["accent_soft"], (center_x, icon_y), self.fs(27))
        pygame.draw.rect(
            surface, C["accent"],
            pygame.Rect(center_x - self.fs(7), icon_y - self.fs(11), self.fs(5), self.fs(22)),
            border_radius=2,
        )
        pygame.draw.rect(
            surface, C["accent"],
            pygame.Rect(center_x + self.fs(2), icon_y - self.fs(11), self.fs(5), self.fs(22)),
            border_radius=2,
        )
        draw_text(
            surface, "GAME PAUSED", self.fonts.get(self.fs(11), bold=True), C["accent"],
            (center_x, card.top + pad + self.fs(66)), anchor="midtop",
        )
        draw_text(
            surface, "Take a breath.", self.fonts.get(self.fs(30), bold=True), C["text"],
            (center_x, card.top + pad + self.fs(86)), anchor="midtop",
        )
        draw_text(
            surface, "Make a fist to resume, or use the buttons below.",
            self.fonts.get(self.fs(13)), C["text_muted"],
            (center_x, card.top + pad + self.fs(130)), anchor="midtop",
        )
        self._draw_buttons(surface, self.pause_buttons, hover_pos, mouse_down)

    def draw_game_over(
        self,
        surface: pygame.Surface,
        game: ChessGame,
        hover_pos: Optional[tuple[float, float]],
        mouse_down: bool,
    ) -> None:
        card = self.gameover_card
        draw_panel(
            surface, card, fill=(21, 28, 34), border=C["border"], radius=20,
            shadow=True, shadow_alpha=130,
        )
        pad = self.fs(26)
        winner = game.outcome_winner
        center = (card.centerx, card.top + pad + self.fs(33))
        pygame.draw.circle(surface, (28, 41, 43), center, self.fs(36))
        pygame.draw.circle(surface, C["accent_soft"], center, self.fs(36), 2)
        if winner is not None:
            piece = chess.Piece(chess.KING, winner)
            self.pieces.draw(
                surface, piece, center, self.fs(68)
            )
        else:
            self.pieces.draw(
                surface, chess.Piece(chess.KING, chess.WHITE),
                (center[0] - self.fs(15), center[1]), self.fs(54),
            )
            self.pieces.draw(
                surface, chess.Piece(chess.KING, chess.BLACK),
                (center[0] + self.fs(15), center[1]), self.fs(54),
            )
        eyebrow = "GAME OVER"
        draw_text(
            surface, eyebrow, self.fonts.get(self.fs(11), bold=True), C["accent"],
            (card.centerx, card.top + pad + self.fs(78)), anchor="midtop",
        )
        draw_text(
            surface, game.outcome_title, self.fonts.get(self.fs(34), bold=True),
            C["text"], (card.centerx, card.top + pad + self.fs(98)), anchor="midtop",
        )
        draw_wrapped_text(
            surface,
            game.outcome_detail,
            self.fonts.get(self.fs(13)),
            C["text_muted"],
            pygame.Rect(
                card.left + pad,
                card.top + pad + self.fs(142),
                card.width - pad * 2,
                self.fs(42),
            ),
            line_gap=self.fs(3),
            align="center",
        )
        result = game.result or ""
        if result:
            pill_w = self.fs(94)
            pill = pygame.Rect(0, 0, pill_w, self.fs(28))
            pill.midtop = (card.centerx, card.top + pad + self.fs(188))
            draw_pill(
                surface, pill, result, self.fonts.get(self.fs(12), bold=True),
                C["text"], (32, 42, 47), C["border"],
            )
        draw_text_alpha(
            surface, "Close this dialog to review the final position.",
            self.fonts.get(self.fs(10)), C["text_faint"],
            (card.centerx, card.bottom - pad - self.fs(128)), 210, anchor="midtop",
        )
        self._draw_buttons(surface, self.gameover_buttons, hover_pos, mouse_down)

    def draw_promotion(
        self,
        surface: pygame.Surface,
        pending: PendingPromotion,
        hover_pos: Optional[tuple[float, float]],
        mouse_down: bool,
    ) -> None:
        card = self.promotion_card
        draw_panel(
            surface, card, fill=(21, 28, 34), border=C["border"], radius=20,
            shadow=True, shadow_alpha=130,
        )
        pad = self.fs(26)
        draw_text(
            surface, "PAWN PROMOTION", self.fonts.get(self.fs(11), bold=True),
            C["gold"], (card.centerx, card.top + pad), anchor="midtop",
        )
        draw_text(
            surface, "Choose your piece", self.fonts.get(self.fs(30), bold=True),
            C["text"], (card.centerx, card.top + pad + self.fs(22)), anchor="midtop",
        )
        draw_text(
            surface, "Your pawn reached the final rank.",
            self.fonts.get(self.fs(13)), C["text_muted"],
            (card.centerx, card.top + pad + self.fs(62)), anchor="midtop",
        )
        labels = {"q": "Queen", "r": "Rook", "b": "Bishop", "n": "Knight"}
        for key, rect in self.promotion_choices.items():
            hovered = bool(hover_pos and rect.collidepoint(hover_pos))
            fill = C["panel_hover"] if hovered else C["panel_alt"]
            border = C["accent"] if hovered else C["border"]
            draw_round_rect(
                surface, rect, fill, self.fs(12), border, 2 if hovered else 1
            )
            symbol = key.upper() if pending.color == chess.WHITE else key
            piece = chess.Piece.from_symbol(symbol)
            self.pieces.draw(
                surface, piece, (rect.centerx, rect.top + self.fs(52)), self.fs(76)
            )
            draw_text(
                surface, labels[key], self.fonts.get(self.fs(13), bold=True),
                C["text"], (rect.centerx, rect.bottom - self.fs(31)), anchor="center",
            )
            shortcut = pygame.Rect(0, 0, self.fs(20), self.fs(20))
            shortcut.topright = (rect.right - self.fs(8), rect.top + self.fs(8))
            draw_round_rect(surface, shortcut, (15, 22, 26), self.fs(5))
            draw_text(
                surface, key.upper(), self.fonts.get(self.fs(9), bold=True),
                C["text_muted"], shortcut.center, anchor="center",
            )
        draw_text(
            surface, "Press Q, R, B, N or Esc", self.fonts.get(self.fs(10)),
            C["text_faint"], (card.left + pad, card.bottom - pad - self.fs(24)),
        )
        self._draw_buttons(surface, self.promotion_buttons, hover_pos, mouse_down)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _draw_buttons(
        self,
        surface: pygame.Surface,
        buttons: dict[str, Button],
        hover_pos: Optional[tuple[float, float]],
        mouse_down: bool,
    ) -> None:
        for button in buttons.values():
            hovered = button.contains(hover_pos)
            button.draw(
                surface,
                self.fonts,
                hovered=hovered,
                pressed=mouse_down and hovered,
            )
