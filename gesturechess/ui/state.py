"""Small shared UI state types."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

import chess


class Screen(Enum):
    MENU = "menu"
    GAME = "game"


class Overlay(Enum):
    NONE = "none"
    HELP = "help"
    PAUSE = "pause"
    PROMOTION = "promotion"
    GAME_OVER = "game_over"


@dataclass
class PendingPromotion:
    source: chess.Square
    target: chess.Square
    color: chess.Color
