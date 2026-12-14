"""Unit tests for the chess rules wrapper (no UI or camera needed)."""

import unittest

import chess

from gesturechess.game.chess_engine import ChessGame


class ChessGameTests(unittest.TestCase):
    def setUp(self):
        self.game = ChessGame()

    def test_initial_position(self):
        self.assertEqual(self.game.turn, chess.WHITE)
        self.assertEqual(self.game.move_count, 0)
        self.assertFalse(self.game.can_undo)
        self.assertFalse(self.game.is_game_over)
        targets = self.game.legal_targets(chess.E2)
        self.assertEqual(targets, {chess.E3, chess.E4})

    def test_legal_and_illegal_moves(self):
        result = self.game.attempt_move(chess.E2, chess.E4)
        self.assertTrue(result.ok)
        self.assertEqual(result.san, "e4")
        self.assertEqual(self.game.turn, chess.BLACK)

        result = self.game.attempt_move(chess.E7, chess.E5)
        self.assertTrue(result.ok)
        self.assertEqual(self.game.move_count, 2)
        self.assertEqual(self.game.turn, chess.WHITE)

        result = self.game.attempt_move(chess.D1, chess.D5)
        self.assertFalse(result.ok)
        self.assertIn("not legal", result.message)
        self.assertEqual(self.game.move_count, 2)

    def test_wrong_turn_and_empty_square(self):
        result = self.game.attempt_move(chess.E7, chess.E5)
        self.assertFalse(result.ok)
        self.assertIn("other player", result.message)

        result = self.game.attempt_move(chess.E4, chess.E5)
        self.assertFalse(result.ok)
        self.assertIn("no piece", result.message)

    def test_undo(self):
        self.game.attempt_move(chess.E2, chess.E4)
        self.game.attempt_move(chess.C7, chess.C5)
        self.assertTrue(self.game.undo())
        self.assertEqual(self.game.turn, chess.BLACK)
        self.assertEqual(self.game.move_count, 1)
        self.assertEqual(self.game.last_move, chess.Move.from_uci("e2e4"))

        self.assertTrue(self.game.undo())
        self.assertEqual(self.game.turn, chess.WHITE)
        self.assertEqual(self.game.move_count, 0)
        self.assertIsNone(self.game.last_move)
        self.assertFalse(self.game.undo())

    def test_history_pairs(self):
        moves = [
            (chess.E2, chess.E4),
            (chess.E7, chess.E5),
            (chess.G1, chess.F3),
        ]
        for source, target in moves:
            self.assertTrue(self.game.attempt_move(source, target).ok)
        self.assertEqual(
            self.game.history_pairs(),
            [(1, "e4", "e5"), (2, "Nf3", "")],
        )

    def test_fools_mate_checkmate(self):
        for source, target in [
            (chess.F2, chess.F3),
            (chess.E7, chess.E5),
            (chess.G2, chess.G4),
            (chess.D8, chess.H4),
        ]:
            result = self.game.attempt_move(source, target)
            self.assertTrue(result.ok, result.message)

        self.assertTrue(result.check)
        self.assertTrue(result.game_over)
        self.assertTrue(self.game.is_game_over)
        self.assertEqual(self.game.result, "0-1")
        self.assertEqual(self.game.outcome_title, "Checkmate")
        self.assertEqual(self.game.outcome_winner, chess.BLACK)
        self.assertIn("Black wins", self.game.outcome_detail)

    def test_stalemate_detection(self):
        self.game.board.set_fen("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
        self.assertTrue(self.game.is_game_over)
        self.assertEqual(self.game.outcome_title, "Stalemate")
        self.assertEqual(self.game.result, "1/2-1/2")
        self.assertIsNone(self.game.outcome_winner)

    def test_castling(self):
        self.game.board.set_fen(
            "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1"
        )
        result = self.game.attempt_move(chess.E1, chess.G1)
        self.assertTrue(result.ok)
        self.assertTrue(result.castle)
        self.assertEqual(self.game.piece_at(chess.G1).symbol(), "K")
        self.assertEqual(self.game.piece_at(chess.F1).symbol(), "R")

    def test_en_passant(self):
        for source, target in [
            (chess.E2, chess.E4),
            (chess.A7, chess.A6),
            (chess.E4, chess.E5),
            (chess.D7, chess.D5),
        ]:
            self.assertTrue(self.game.attempt_move(source, target).ok)

        result = self.game.attempt_move(chess.E5, chess.D6)
        self.assertTrue(result.ok)
        self.assertTrue(result.en_passant)
        self.assertTrue(result.captured)
        self.assertIsNone(self.game.piece_at(chess.D5))

    def test_promotion_requires_choice(self):
        self.game.board.set_fen("8/P7/8/8/8/8/8/K6k w - - 0 1")
        result = self.game.attempt_move(chess.A7, chess.A8)
        self.assertFalse(result.ok)
        self.assertTrue(result.needs_promotion)
        self.assertEqual(self.game.move_count, 0)

        result = self.game.attempt_move(chess.A7, chess.A8, promotion="q")
        self.assertTrue(result.ok)
        self.assertTrue(result.promotion)
        self.assertEqual(self.game.piece_at(chess.A8).symbol(), "Q")

        self.game.undo()
        result = self.game.attempt_move(chess.A7, chess.A8, promotion="n")
        self.assertTrue(result.ok)
        self.assertEqual(self.game.piece_at(chess.A8).symbol(), "N")

    def test_reset(self):
        self.game.attempt_move(chess.E2, chess.E4)
        self.game.reset()
        self.assertEqual(self.game.turn, chess.WHITE)
        self.assertEqual(self.game.move_count, 0)
        self.assertIsNone(self.game.last_move)
        self.assertEqual(self.game.board.fen(), chess.Board().fen())

    def test_threefold_repetition_draw(self):
        # Shuffle knights back and forth three times.
        for _ in range(2):
            for source, target in [
                (chess.G1, chess.F3),
                (chess.G8, chess.F6),
                (chess.F3, chess.G1),
                (chess.F6, chess.G8),
            ]:
                self.assertTrue(self.game.attempt_move(source, target).ok)
        self.assertEqual(self.game.result, "1/2-1/2")
        self.assertIn("repetition", self.game.outcome_detail.lower())


if __name__ == "__main__":
    unittest.main()
