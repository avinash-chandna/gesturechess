"""Procedural, high-resolution chess piece sprites.

The project bundles DejaVu Sans, whose filled chess glyphs provide clean
silhouettes. We add gradients, a contrasting outline and a soft shadow so the
pieces stay readable on both board colours without needing image assets.
"""

from __future__ import annotations

import math
from typing import Optional

import chess
import pygame

from ..config import FONT_REGULAR, PIECE_GLYPHS

WHITE_FILL_TOP = (255, 250, 237)
WHITE_FILL_BOTTOM = (213, 196, 165)
WHITE_OUTLINE = (49, 40, 30)

BLACK_FILL_TOP = (68, 80, 82)
BLACK_FILL_BOTTOM = (13, 18, 20)
BLACK_OUTLINE = (224, 205, 170)


class PieceRenderer:
    """Renders and caches piece sprites at the requested pixel size."""

    def __init__(self, font_path: Optional[str] = None) -> None:
        self._font_path = str(font_path or FONT_REGULAR)
        self._cache: dict[tuple[str, bool, int], pygame.Surface] = {}

    def get(self, piece: chess.Piece, size: int) -> pygame.Surface:
        return self.get_symbol(piece.symbol(), size)

    def get_symbol(self, symbol: str, size: int) -> pygame.Surface:
        """Get a sprite from a FEN symbol such as 'N' or 'p'."""
        is_white = symbol.isupper()
        key = (symbol.lower(), is_white, max(12, int(size)))
        if key not in self._cache:
            if len(self._cache) > 180:
                self._cache.clear()
            self._cache[key] = self._render(
                key[0], is_white, key[2]
            )
        return self._cache[key]

    def draw(
        self,
        surface: pygame.Surface,
        piece: chess.Piece,
        center: tuple[int, int],
        size: int,
        scale: float = 1.0,
    ) -> pygame.Rect:
        sprite = self.get(piece, size)
        if scale != 1.0:
            sprite = pygame.transform.smoothscale(
                sprite,
                (
                    max(1, int(sprite.get_width() * scale)),
                    max(1, int(sprite.get_height() * scale)),
                ),
            )
        rect = sprite.get_rect(center=center)
        surface.blit(sprite, rect)
        return rect

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------
    def _render(self, symbol: str, is_white: bool, target_size: int) -> pygame.Surface:
        glyph = PIECE_GLYPHS[symbol]
        # Supersample heavily, then downscale for clean anti-aliased edges.
        render_size = max(240, int(target_size * 3.0))
        font = pygame.font.Font(self._font_path, render_size)

        reference = font.render(glyph, True, (255, 255, 255))
        bounds = reference.get_bounding_rect(min_alpha=10)
        if bounds.width <= 0 or bounds.height <= 0:
            # Extremely unlikely fallback if a font lacks chess glyphs.
            return self._fallback(target_size, is_white)

        outline_px = max(3, int(render_size * 0.022))
        shadow_offset = max(2, int(render_size * 0.018))
        pad = outline_px + shadow_offset + 4

        canvas = pygame.Surface(
            (bounds.width + pad * 2, bounds.height + pad * 2),
            pygame.SRCALPHA,
        )

        fill_top = WHITE_FILL_TOP if is_white else BLACK_FILL_TOP
        fill_bottom = WHITE_FILL_BOTTOM if is_white else BLACK_FILL_BOTTOM
        outline_color = WHITE_OUTLINE if is_white else BLACK_OUTLINE

        # Soft shadow: a few offset silhouettes with low opacity.
        shadow_glyph = font.render(glyph, True, (0, 0, 0))
        shadow_glyph = shadow_glyph.subsurface(bounds).copy()
        shadow_glyph.set_alpha(65)
        for dx, dy in ((0, 0), (2, 2), (4, 4), (6, 6)):
            canvas.blit(
                shadow_glyph,
                (
                    pad + shadow_offset + dx,
                    pad + shadow_offset + dy,
                ),
            )

        # Outline by stamping the glyph in a ring around the fill.
        outline_glyph = font.render(glyph, True, outline_color)
        outline_glyph = outline_glyph.subsurface(bounds).copy()
        offsets = 8
        for index in range(offsets):
            angle = index * (math.tau / offsets)
            dx = round(math.cos(angle) * outline_px)
            dy = round(math.sin(angle) * outline_px)
            canvas.blit(outline_glyph, (pad + dx, pad + dy))

        # Gradient-filled glyph, masked by the text alpha.
        gradient = pygame.Surface((bounds.width, bounds.height), pygame.SRCALPHA)
        for y in range(bounds.height):
            t = y / max(1, bounds.height - 1)
            color = (
                int(fill_top[0] + (fill_bottom[0] - fill_top[0]) * t),
                int(fill_top[1] + (fill_bottom[1] - fill_top[1]) * t),
                int(fill_top[2] + (fill_bottom[2] - fill_top[2]) * t),
            )
            pygame.draw.line(
                gradient, (*color, 255), (0, y), (bounds.width, y)
            )
        fill_glyph = reference.subsurface(bounds).copy()
        gradient.blit(fill_glyph, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        canvas.blit(gradient, (pad, pad))

        # A tiny upper-left specular highlight adds depth without hiding the
        # silhouette.
        highlight = pygame.Surface(
            (max(4, bounds.width // 4), max(4, bounds.height // 12)),
            pygame.SRCALPHA,
        )
        pygame.draw.ellipse(
            highlight,
            (255, 255, 255, 28 if is_white else 20),
            highlight.get_rect(),
        )
        canvas.blit(
            highlight,
            (pad + bounds.width // 5, pad + bounds.height // 5),
        )

        content_size = max(16, int(target_size * 0.94))
        scale = content_size / max(canvas.width, canvas.height)
        final_size = (
            max(1, int(round(canvas.width * scale))),
            max(1, int(round(canvas.height * scale))),
        )
        return pygame.transform.smoothscale(canvas, final_size)

    @staticmethod
    def _fallback(size: int, is_white: bool) -> pygame.Surface:
        surface = pygame.Surface((size, size), pygame.SRCALPHA)
        color = (245, 240, 225) if is_white else (20, 25, 28)
        pygame.draw.circle(surface, color, (size // 2, size // 2), size // 3)
        return surface
