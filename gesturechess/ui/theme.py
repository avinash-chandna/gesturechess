"""Shared visual language for GestureChess: colours, fonts and drawing tools."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Optional

import numpy as np
import pygame

from ..config import COLORS, FONT_BOLD, FONT_REGULAR

C = COLORS


class Fonts:
    """Cached font loader with graceful fallbacks."""

    def __init__(self) -> None:
        self._cache: dict[tuple[int, bool], pygame.font.Font] = {}
        self._regular_path = self._find_path(FONT_REGULAR, "dejavusans")
        self._bold_path = self._find_path(FONT_BOLD, "dejavusansbold")

    @staticmethod
    def _find_path(preferred: Path, system_name: str) -> Optional[str]:
        if preferred.exists():
            return str(preferred)
        match = pygame.font.match_font(system_name)
        return match

    def get(self, size: int, bold: bool = False) -> pygame.font.Font:
        size = max(8, int(round(size)))
        key = (size, bold)
        if key not in self._cache:
            path = self._bold_path if bold else self._regular_path
            if path:
                self._cache[key] = pygame.font.Font(path, size)
            else:
                self._cache[key] = pygame.font.SysFont(
                    "segoeui,arial", size, bold=bold
                )
        return self._cache[key]


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def lerp_color(
    first: tuple[int, int, int], second: tuple[int, int, int], t: float
) -> tuple[int, int, int]:
    t = clamp(t, 0.0, 1.0)
    return tuple(int(lerp(first[i], second[i], t)) for i in range(3))


def draw_text(
    surface: pygame.Surface,
    text: str,
    font: pygame.font.Font,
    color: tuple[int, ...],
    pos: tuple[float, float],
    anchor: str = "topleft",
) -> pygame.Rect:
    image = font.render(text, True, color)
    rect = image.get_rect()
    setattr(rect, anchor, (round(pos[0]), round(pos[1])))
    surface.blit(image, rect)
    return rect


def draw_text_alpha(
    surface: pygame.Surface,
    text: str,
    font: pygame.font.Font,
    color: tuple[int, ...],
    pos: tuple[float, float],
    alpha: int,
    anchor: str = "topleft",
) -> pygame.Rect:
    image = font.render(text, True, color).convert_alpha()
    image.set_alpha(alpha)
    rect = image.get_rect()
    setattr(rect, anchor, (round(pos[0]), round(pos[1])))
    surface.blit(image, rect)
    return rect


def draw_round_rect(
    surface: pygame.Surface,
    rect: pygame.Rect,
    color: tuple[int, ...],
    radius: int = 12,
    border_color: Optional[tuple[int, ...]] = None,
    border_width: int = 1,
) -> None:
    radius = max(0, min(radius, rect.width // 2, rect.height // 2))
    pygame.draw.rect(surface, color, rect, border_radius=radius)
    if border_color is not None and border_width > 0:
        pygame.draw.rect(
            surface,
            border_color,
            rect,
            width=border_width,
            border_radius=radius,
        )


def draw_panel(
    surface: pygame.Surface,
    rect: pygame.Rect,
    fill: tuple[int, ...] = C["panel"],
    border: Optional[tuple[int, ...]] = C["border_soft"],
    radius: int = 16,
    shadow: bool = True,
    shadow_alpha: int = 65,
) -> None:
    if shadow:
        shadow_surface = pygame.Surface(
            (rect.width + 24, rect.height + 24), pygame.SRCALPHA
        )
        pygame.draw.rect(
            shadow_surface,
            (0, 0, 0, shadow_alpha),
            (12, 15, rect.width, rect.height),
            border_radius=radius,
        )
        surface.blit(shadow_surface, (rect.x - 12, rect.y - 12))
    draw_round_rect(surface, rect, fill, radius, border)


def draw_alpha_rect(
    surface: pygame.Surface,
    rect: pygame.Rect,
    color: tuple[int, int, int],
    alpha: int,
    radius: int = 0,
) -> None:
    overlay = pygame.Surface(rect.size, pygame.SRCALPHA)
    pygame.draw.rect(
        overlay,
        (*color, max(0, min(255, alpha))),
        overlay.get_rect(),
        border_radius=radius,
    )
    surface.blit(overlay, rect.topleft)


def make_vertical_gradient(
    size: tuple[int, int],
    top: tuple[int, int, int],
    bottom: tuple[int, int, int],
) -> pygame.Surface:
    width, height = size
    surface = pygame.Surface(size).convert()
    for y in range(height):
        t = y / max(1, height - 1)
        color = lerp_color(top, bottom, t)
        pygame.draw.line(surface, color, (0, y), (width, y))
    return surface


def make_radial_glow(
    radius: int,
    color: tuple[int, int, int],
    max_alpha: int = 70,
) -> pygame.Surface:
    """Create a soft circular glow with a smooth falloff."""
    radius = max(2, int(radius))
    size = radius * 2
    y, x = np.ogrid[-radius:radius, -radius:radius]
    distance = np.sqrt(x * x + y * y) / radius
    falloff = np.clip(1.0 - distance, 0.0, 1.0) ** 2.2
    alpha = np.clip(falloff * max_alpha, 0, 255).astype(np.uint8)
    rgba = np.zeros((size, size, 4), dtype=np.uint8)
    rgba[..., 0] = color[0]
    rgba[..., 1] = color[1]
    rgba[..., 2] = color[2]
    rgba[..., 3] = alpha
    surface = pygame.image.frombuffer(rgba.tobytes(), (size, size), "RGBA")
    try:
        return surface.convert_alpha()
    except pygame.error:
        return surface


def wrap_text(
    text: str, font: pygame.font.Font, max_width: int
) -> list[str]:
    """Wrap text on spaces, preserving explicit newlines."""
    lines: list[str] = []
    for paragraph in text.split("\n"):
        if not paragraph:
            lines.append("")
            continue
        words = paragraph.split(" ")
        current = ""
        for word in words:
            candidate = f"{current} {word}".strip()
            if font.size(candidate)[0] <= max_width or not current:
                current = candidate
            else:
                lines.append(current)
                current = word
        if current:
            lines.append(current)
    return lines


def draw_wrapped_text(
    surface: pygame.Surface,
    text: str,
    font: pygame.font.Font,
    color: tuple[int, ...],
    rect: pygame.Rect,
    line_gap: int = 5,
    align: str = "left",
) -> int:
    lines = wrap_text(text, font, rect.width)
    y = rect.y
    for line in lines:
        if y + font.get_linesize() > rect.bottom + line_gap:
            break
        x = rect.x
        if align == "center":
            x = rect.centerx - font.size(line)[0] // 2
        draw_text(surface, line, font, color, (x, y))
        y += font.get_linesize() + line_gap
    return y


def draw_pill(
    surface: pygame.Surface,
    rect: pygame.Rect,
    label: str,
    font: pygame.font.Font,
    fg: tuple[int, ...],
    bg: tuple[int, ...],
    border: Optional[tuple[int, ...]] = None,
    dot_color: Optional[tuple[int, ...]] = None,
) -> None:
    draw_round_rect(surface, rect, bg, rect.height // 2, border, 1)
    text_x = rect.centerx
    if dot_color is not None:
        dot_x = rect.x + 13
        pygame.draw.circle(surface, dot_color, (dot_x, rect.centery), 4)
        text_x = rect.centerx + 5
    image = font.render(label, True, fg)
    image_rect = image.get_rect(center=(text_x, rect.centery))
    surface.blit(image, image_rect)


def draw_ring(
    surface: pygame.Surface,
    center: tuple[int, int],
    radius: int,
    color: tuple[int, ...],
    width: int = 2,
) -> None:
    pygame.draw.circle(surface, color, center, radius, width)


def draw_progress_arc(
    surface: pygame.Surface,
    center: tuple[int, int],
    radius: int,
    progress: float,
    color: tuple[int, ...],
    width: int = 4,
    start_angle: float = -90.0,
) -> None:
    progress = clamp(progress, 0.0, 1.0)
    if progress <= 0:
        return
    rect = pygame.Rect(
        center[0] - radius, center[1] - radius, radius * 2, radius * 2
    )
    # pygame arcs use radians and go counter-clockwise.
    start = math.radians(start_angle)
    end = start + math.radians(360.0 * progress)
    pygame.draw.arc(surface, color, rect, start, end, width)


def draw_checker_texture(
    surface: pygame.Surface,
    rect: pygame.Rect,
    cell: int = 28,
    alpha: int = 7,
) -> None:
    overlay = pygame.Surface(rect.size, pygame.SRCALPHA)
    for row in range(rect.height // cell + 2):
        for col in range(rect.width // cell + 2):
            if (row + col) % 2 == 0:
                pygame.draw.rect(
                    overlay,
                    (255, 255, 255, alpha),
                    (col * cell, row * cell, cell, cell),
                )
    surface.blit(overlay, rect.topleft)


def ease_out_cubic(t: float) -> float:
    t = clamp(t, 0.0, 1.0)
    return 1 - (1 - t) ** 3


def pulse(time_seconds: float, speed: float = 2.4) -> float:
    """A 0..1..0 pulse that can drive subtle highlights."""
    return 0.5 + 0.5 * math.sin(time_seconds * speed)


def truncate_text(
    text: str, font: pygame.font.Font, max_width: int
) -> str:
    if font.size(text)[0] <= max_width:
        return text
    ellipsis = "..."
    while text and font.size(text + ellipsis)[0] > max_width:
        text = text[:-1]
    return text + ellipsis


def draw_dotted_line(
    surface: pygame.Surface,
    start: tuple[int, int],
    end: tuple[int, int],
    color: tuple[int, ...],
    dash: int = 4,
    gap: int = 5,
    width: int = 1,
) -> None:
    dx = end[0] - start[0]
    dy = end[1] - start[1]
    distance = math.hypot(dx, dy)
    if distance == 0:
        return
    ux, uy = dx / distance, dy / distance
    position = 0.0
    while position < distance:
        next_position = min(distance, position + dash)
        pygame.draw.line(
            surface,
            color,
            (
                round(start[0] + ux * position),
                round(start[1] + uy * position),
            ),
            (
                round(start[0] + ux * next_position),
                round(start[1] + uy * next_position),
            ),
            width,
        )
        position = next_position + gap


def draw_gesture_cursor(
    surface: pygame.Surface,
    pos: tuple[float, float],
    active: bool,
    pinching: bool,
    progress: float,
    time_seconds: float,
) -> None:
    """Glowing ring cursor used for hand control."""
    x, y = int(pos[0]), int(pos[1])
    if not active:
        return

    glow = pygame.Surface((80, 80), pygame.SRCALPHA)
    radius = 24 + int(2 * pulse(time_seconds, 4.0))
    for layer in range(7, 0, -1):
        alpha = int(5 + (7 - layer) * 3)
        pygame.draw.circle(
            glow,
            (*C["accent"], alpha),
            (40, 40),
            radius + layer * 3,
            2,
        )
    surface.blit(glow, (x - 40, y - 40))

    ring_color = C["gold"] if pinching else C["accent"]
    pygame.draw.circle(surface, (8, 13, 16), (x, y), 18, 3)
    pygame.draw.circle(surface, ring_color, (x, y), 18, 2)
    pygame.draw.circle(surface, ring_color, (x, y), 5 if not pinching else 8)

    if progress > 0:
        draw_progress_arc(
            surface, (x, y), 26, progress, C["gold"], 3, start_angle=90
        )
    if pinching:
        pygame.draw.circle(surface, C["gold"], (x, y), 3)


def draw_focus_ring(
    surface: pygame.Surface,
    rect: pygame.Rect,
    color: tuple[int, ...],
    radius: int = 12,
) -> None:
    pygame.draw.rect(
        surface, color, rect.inflate(6, 6), width=2, border_radius=radius + 3
    )
