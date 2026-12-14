"""Rendering and hit-testing for the chessboard."""

from __future__ import annotations

from typing import Optional, Set

import chess
import pygame

from ..game.chess_engine import ChessGame
from .pieces import PieceRenderer
from .theme import (
    C,
    Fonts,
    clamp,
    draw_panel,
    draw_text,
    pulse,
)


class BoardView:
    """A responsive, white-side-bottom chessboard."""

    def __init__(self, piece_renderer: PieceRenderer, fonts: Fonts) -> None:
        self.pieces = piece_renderer
        self.fonts = fonts
        self.outer_rect = pygame.Rect(0, 0, 0, 0)
        self.rect = pygame.Rect(0, 0, 0, 0)  # just the 64 squares
        self.square_size = 0
        self._margin = 28

    # ------------------------------------------------------------------
    # Geometry
    # ------------------------------------------------------------------
    def set_outer_rect(self, rect: pygame.Rect) -> None:
        """Fit an 8x8 board inside the supplied card area."""
        self.outer_rect = pygame.Rect(rect)
        self._margin = int(
            clamp(min(rect.width, rect.height) * 0.04, 22, 34)
        )
        available = min(rect.width, rect.height) - self._margin * 2
        self.square_size = max(8, available // 8)
        board_size = self.square_size * 8
        self.rect = pygame.Rect(
            rect.centerx - board_size // 2,
            rect.centery - board_size // 2,
            board_size,
            board_size,
        )

    def square_rect(self, square: chess.Square) -> pygame.Rect:
        file_index = chess.square_file(square)
        rank_index = chess.square_rank(square)
        return pygame.Rect(
            self.rect.x + file_index * self.square_size,
            self.rect.y + (7 - rank_index) * self.square_size,
            self.square_size,
            self.square_size,
        )

    def square_center(self, square: chess.Square) -> tuple[int, int]:
        return self.square_rect(square).center

    def square_at(self, pos: Optional[tuple[float, float]]) -> Optional[chess.Square]:
        if pos is None or not self.rect.collidepoint(pos):
            return None
        x = int((pos[0] - self.rect.x) // self.square_size)
        y = int((pos[1] - self.rect.y) // self.square_size)
        if not (0 <= x < 8 and 0 <= y < 8):
            return None
        return chess.square(x, 7 - y)

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------
    def draw(
        self,
        surface: pygame.Surface,
        game: ChessGame,
        selected: Optional[chess.Square] = None,
        legal_targets: Optional[Set[chess.Square]] = None,
        hover_square: Optional[chess.Square] = None,
        cursor_active: bool = False,
        time_seconds: float = 0.0,
    ) -> None:
        if self.rect.width <= 0:
            return
        legal_targets = legal_targets or set()

        # Card, frame, coordinates.
        draw_panel(
            surface,
            self.outer_rect,
            fill=(17, 23, 27),
            border=(45, 58, 65),
            radius=20,
            shadow=True,
            shadow_alpha=85,
        )
        pygame.draw.rect(
            surface,
            C["board_edge"],
            self.rect.inflate(12, 12),
            border_radius=6,
        )
        self._draw_squares(surface)

        overlay = pygame.Surface(self.rect.size, pygame.SRCALPHA)

        # Last move tint sits underneath selection and legal-move indicators.
        if game.last_move is not None:
            for square in (game.last_move.from_square, game.last_move.to_square):
                rect = self.square_rect(square).move(-self.rect.x, -self.rect.y)
                pygame.draw.rect(
                    overlay, (*C["board_highlight"], 45), rect
                )

        # A checked king gets a pulsing red square.
        checked_square = game.checked_king_square
        if checked_square is not None:
            intensity = 55 + int(30 * pulse(time_seconds, 3.0))
            rect = self.square_rect(checked_square).move(
                -self.rect.x, -self.rect.y
            )
            pygame.draw.rect(overlay, (*C["board_check"], intensity), rect)

        # Selection glow.
        if selected is not None:
            rect = self.square_rect(selected).move(-self.rect.x, -self.rect.y)
            pygame.draw.rect(
                overlay, (*C["board_selected"], 62), rect
            )

        # Legal move dots / capture rings.
        source_piece = game.piece_at(selected) if selected is not None else None
        for target in legal_targets:
            rect = self.square_rect(target).move(-self.rect.x, -self.rect.y)
            is_capture = game.piece_at(target) is not None
            if (
                source_piece is not None
                and source_piece.piece_type == chess.PAWN
                and game.board.ep_square == target
            ):
                is_capture = True
            if is_capture:
                pygame.draw.circle(
                    overlay,
                    (*C["accent"], 210),
                    rect.center,
                    int(self.square_size * 0.36),
                    4,
                )
                pygame.draw.circle(
                    overlay,
                    (10, 20, 18, 65),
                    rect.center,
                    int(self.square_size * 0.36),
                    2,
                )
            else:
                pygame.draw.circle(
                    overlay,
                    (*C["accent"], 190),
                    rect.center,
                    max(4, int(self.square_size * 0.115)),
                )

        # Hover is intentionally subtle; the cursor already marks the aim.
        if hover_square is not None:
            rect = self.square_rect(hover_square).move(
                -self.rect.x, -self.rect.y
            )
            if cursor_active:
                pygame.draw.rect(
                    overlay, (255, 255, 255, 28), rect, border_radius=2
                )

        surface.blit(overlay, self.rect.topleft)

        if selected is not None:
            pygame.draw.rect(
                surface,
                C["accent"],
                self.square_rect(selected).inflate(-4, -4),
                width=3,
                border_radius=3,
            )

        if checked_square is not None:
            pulse_alpha = int(135 + 100 * pulse(time_seconds, 3.0))
            check_overlay = pygame.Surface(self.rect.size, pygame.SRCALPHA)
            pygame.draw.rect(
                check_overlay,
                (*C["board_check"], pulse_alpha),
                self.square_rect(checked_square).move(
                    -self.rect.x, -self.rect.y
                ).inflate(-4, -4),
                width=3,
                border_radius=3,
            )
            surface.blit(check_overlay, self.rect.topleft)

        self._draw_pieces(surface, game, selected)
        self._draw_coordinates(surface)

    def _draw_squares(self, surface: pygame.Surface) -> None:
        for rank in range(8):
            for file_index in range(8):
                color = (
                    C["board_light"]
                    if (rank + file_index) % 2 == 0
                    else C["board_dark"]
                )
                pygame.draw.rect(
                    surface,
                    color,
                    (
                        self.rect.x + file_index * self.square_size,
                        self.rect.y + rank * self.square_size,
                        self.square_size,
                        self.square_size,
                    ),
                )
        # Crisp inner edge.
        pygame.draw.rect(surface, (12, 18, 21), self.rect, width=1)

    def _draw_pieces(
        self,
        surface: pygame.Surface,
        game: ChessGame,
        selected: Optional[chess.Square],
    ) -> None:
        for square, piece in game.board.piece_map().items():
            rect = self.square_rect(square)
            scale = 1.03 if square == selected else 1.0
            self.pieces.draw(
                surface,
                piece,
                rect.center,
                int(self.square_size * 0.98),
                scale=scale,
            )

    def _draw_coordinates(self, surface: pygame.Surface) -> None:
        font = self.fonts.get(max(10, int(self.square_size * 0.16)))
        for file_index in range(8):
            label = chr(ord("a") + file_index)
            x = self.rect.x + file_index * self.square_size + self.square_size // 2
            draw_text(
                surface,
                label,
                font,
                C["board_label"],
                (x, self.rect.bottom + self._margin // 2 + 2),
                anchor="center",
            )
        for rank in range(8):
            label = str(8 - rank)
            y = self.rect.y + rank * self.square_size + self.square_size // 2
            draw_text(
                surface,
                label,
                font,
                C["board_label"],
                (self.rect.x - self._margin // 2, y),
                anchor="center",
            )

    # ------------------------------------------------------------------
    # Effects
    # ------------------------------------------------------------------
    def draw_gesture_aim(
        self,
        surface: pygame.Surface,
        square: Optional[chess.Square],
        is_pinching: bool,
    ) -> None:
        """A small bracket around the square under the gesture cursor."""
        if square is None:
            return
        rect = self.square_rect(square).inflate(-5, -5)
        color = C["gold"] if is_pinching else C["accent"]
        length = max(7, self.square_size // 5)
        for corner_x, corner_y, dx, dy in (
            (rect.left, rect.top, 1, 1),
            (rect.right, rect.top, -1, 1),
            (rect.left, rect.bottom, 1, -1),
            (rect.right, rect.bottom, -1, -1),
        ):
            pygame.draw.line(
                surface,
                color,
                (corner_x, corner_y),
                (corner_x + dx * length, corner_y),
                2,
            )
            pygame.draw.line(
                surface,
                color,
                (corner_x, corner_y),
                (corner_x, corner_y + dy * length),
                2,
            )
