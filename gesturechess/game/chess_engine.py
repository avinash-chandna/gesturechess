"""Chess rules wrapper around python-chess.

This module contains *only* chess logic. It knows nothing about cameras,
gestures, Pygame or how the game is displayed.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import chess

PROMOTION_PIECES = {
    "q": chess.QUEEN,
    "r": chess.ROOK,
    "b": chess.BISHOP,
    "n": chess.KNIGHT,
}


@dataclass(frozen=True)
class MoveResult:
    """Outcome of an attempt to play a move."""

    ok: bool
    message: str = ""
    needs_promotion: bool = False
    move: Optional[chess.Move] = None
    san: str = ""
    captured: bool = False
    castle: bool = False
    en_passant: bool = False
    promotion: bool = False
    check: bool = False
    game_over: bool = False


class ChessGame:
    """A two-player game of chess with undo and restart support."""

    def __init__(self) -> None:
        self.board = chess.Board()
        self.last_move: Optional[chess.Move] = None
        self._san_history: list[str] = []

    # ------------------------------------------------------------------
    # Basic board information
    # ------------------------------------------------------------------
    @property
    def turn(self) -> chess.Color:
        return self.board.turn

    @property
    def turn_name(self) -> str:
        return "White" if self.board.turn == chess.WHITE else "Black"

    @property
    def can_undo(self) -> bool:
        return bool(self.board.move_stack)

    @property
    def move_count(self) -> int:
        return len(self._san_history)

    @property
    def last_san(self) -> str:
        return self._san_history[-1] if self._san_history else ""

    @property
    def is_check(self) -> bool:
        return self.board.is_check()

    @property
    def checked_king_square(self) -> Optional[chess.Square]:
        if not self.board.is_check():
            return None
        return self.board.king(self.board.turn)

    @property
    def is_game_over(self) -> bool:
        return self._outcome()[0] is not None

    @property
    def result(self) -> Optional[str]:
        return self._outcome()[0]

    @property
    def outcome_title(self) -> str:
        """Short heading such as 'Checkmate' or 'Stalemate'."""
        return self._outcome()[1]

    @property
    def outcome_detail(self) -> str:
        """A sentence describing the result."""
        return self._outcome()[2]

    @property
    def outcome_winner(self) -> Optional[chess.Color]:
        """Winning colour, or None for a draw / ongoing game."""
        return self._outcome()[3]

    def piece_at(self, square: chess.Square) -> Optional[chess.Piece]:
        return self.board.piece_at(square)

    def legal_targets(self, source: chess.Square) -> set[chess.Square]:
        """All destination squares for a piece, ignoring promotion choice."""
        return {
            move.to_square
            for move in self.board.legal_moves
            if move.from_square == source
        }

    def needs_promotion(
        self, source: chess.Square, target: chess.Square
    ) -> bool:
        candidates = self._legal_candidates(source, target)
        return bool(candidates) and any(move.promotion for move in candidates)

    def _legal_candidates(
        self, source: chess.Square, target: chess.Square
    ) -> list[chess.Move]:
        return [
            move
            for move in self.board.legal_moves
            if move.from_square == source and move.to_square == target
        ]

    # ------------------------------------------------------------------
    # Playing moves
    # ------------------------------------------------------------------
    def attempt_move(
        self,
        source: chess.Square,
        target: chess.Square,
        promotion: Optional[str] = None,
    ) -> MoveResult:
        """Try to move a piece, applying all normal chess rules.

        If the move is a promotion and ``promotion`` is not supplied, the
        result asks the UI to show a promotion chooser. The UI then calls this
        method again with one of ``"q"``, ``"r"``, ``"b"`` or ``"n"``.
        """
        if self.is_game_over:
            return MoveResult(False, "The game is already over.")

        piece = self.board.piece_at(source)
        if piece is None:
            return MoveResult(False, "There is no piece on that square.")
        if piece.color != self.board.turn:
            return MoveResult(False, "That piece belongs to the other player.")

        candidates = self._legal_candidates(source, target)
        if not candidates:
            return MoveResult(False, "That move is not legal.")

        promotion_moves = [move for move in candidates if move.promotion]
        if promotion_moves:
            if promotion is None:
                return MoveResult(
                    False, "Choose a promotion piece.", needs_promotion=True
                )
            promotion_key = promotion.lower()
            if promotion_key not in PROMOTION_PIECES:
                return MoveResult(
                    False, "Choose a promotion piece.", needs_promotion=True
                )
            wanted = PROMOTION_PIECES[promotion_key]
            matching = [move for move in candidates if move.promotion == wanted]
            if not matching:
                return MoveResult(False, "That promotion is not legal.")
            move = matching[0]
        else:
            move = candidates[0]

        # Gather presentation details before the board changes.
        san = self.board.san(move)
        captured = self.board.is_capture(move)
        castle = self.board.is_castling(move)
        en_passant = self.board.is_en_passant(move)
        is_promotion = move.promotion is not None

        self.board.push(move)
        self._san_history.append(san)
        self.last_move = move

        game_over = self.is_game_over
        return MoveResult(
            True,
            message=san,
            move=move,
            san=san,
            captured=captured,
            castle=castle,
            en_passant=en_passant,
            promotion=is_promotion,
            check=self.board.is_check(),
            game_over=game_over,
        )

    def undo(self) -> bool:
        """Take back the most recent half-move. Returns True on success."""
        if not self.board.move_stack:
            return False
        self.board.pop()
        if self._san_history:
            self._san_history.pop()
        self.last_move = self.board.peek() if self.board.move_stack else None
        return True

    def reset(self) -> None:
        self.board.reset()
        self.last_move = None
        self._san_history.clear()

    # ------------------------------------------------------------------
    # History and status
    # ------------------------------------------------------------------
    def history_pairs(self) -> list[tuple[int, str, str]]:
        """Return move history as (full-move number, white SAN, black SAN)."""
        pairs: list[tuple[int, str, str]] = []
        for index in range(0, len(self._san_history), 2):
            white = self._san_history[index]
            black = (
                self._san_history[index + 1]
                if index + 1 < len(self._san_history)
                else ""
            )
            pairs.append((index // 2 + 1, white, black))
        return pairs

    def status_line(self) -> str:
        """A short human-readable line for the sidebar."""
        if self.is_game_over:
            return self.outcome_title
        if self.is_check:
            return f"{self.turn_name} is in check"
        return f"{self.turn_name} to move"

    def _outcome(
        self,
    ) -> tuple[Optional[str], str, str, Optional[chess.Color]]:
        """Return (result, title, detail, winner) for the current position."""
        board = self.board
        if board.is_checkmate():
            winner = not board.turn
            name = "White" if winner == chess.WHITE else "Black"
            result = "1-0" if winner == chess.WHITE else "0-1"
            return (
                result,
                "Checkmate",
                f"{name} wins by checkmate.",
                winner,
            )
        if board.is_stalemate():
            return (
                "1/2-1/2",
                "Stalemate",
                "Draw by stalemate: the side to move has no legal moves.",
                None,
            )
        if board.is_insufficient_material():
            return (
                "1/2-1/2",
                "Draw",
                "Draw by insufficient material.",
                None,
            )
        if board.is_seventyfive_moves():
            return (
                "1/2-1/2",
                "Draw",
                "Draw by the 75-move rule.",
                None,
            )
        if board.is_fivefold_repetition():
            return (
                "1/2-1/2",
                "Draw",
                "Draw by fivefold repetition.",
                None,
            )
        # Claimable draws are applied automatically for a friendlier local
        # game: 50-move rule and threefold repetition.
        if board.is_fifty_moves():
            return (
                "1/2-1/2",
                "Draw",
                "Draw by the 50-move rule.",
                None,
            )
        if board.is_repetition(3):
            return (
                "1/2-1/2",
                "Draw",
                "Draw by threefold repetition.",
                None,
            )
        return None, "", "", None
