"""Reusable UI widgets."""

from __future__ import annotations

import math
from typing import Optional

import pygame

from .theme import C, Fonts, draw_round_rect, lerp_color


ButtonVariant = str


class Button:
    """A rounded button that supports mouse and gesture hovering."""

    def __init__(
        self,
        key: str,
        label: str,
        rect: pygame.Rect,
        variant: ButtonVariant = "secondary",
        icon: Optional[str] = None,
        enabled: bool = True,
        font_size: Optional[int] = None,
        radius: int = 12,
    ) -> None:
        self.key = key
        self.label = label
        self.rect = pygame.Rect(rect)
        self.variant = variant
        self.icon = icon
        self.enabled = enabled
        self.font_size = font_size
        self.radius = radius

    def contains(self, pos: Optional[tuple[float, float]]) -> bool:
        return bool(pos and self.rect.collidepoint(pos))

    def draw(
        self,
        surface: pygame.Surface,
        fonts: Fonts,
        hovered: bool = False,
        pressed: bool = False,
        focused: bool = False,
        time_seconds: float = 0.0,
    ) -> None:
        rect = self.rect.copy()
        if pressed and self.enabled:
            rect.y += 1

        if not self.enabled:
            fill = (24, 31, 37)
            border = (36, 45, 52)
            text_color = (80, 93, 102)
        elif self.variant == "primary":
            base = C["accent"]
            fill = lerp_color(base, (255, 255, 255), 0.12) if hovered else base
            border = fill
            text_color = (7, 22, 20)
        elif self.variant == "danger":
            base = (80, 40, 39)
            fill = lerp_color(base, C["danger"], 0.16) if hovered else base
            border = C["danger_dark"]
            text_color = (255, 220, 215)
        elif self.variant == "ghost":
            fill = (27, 36, 43) if hovered else (0, 0, 0, 0)
            border = (47, 60, 70) if hovered else None
            text_color = C["text"] if hovered else C["text_muted"]
        else:
            fill = C["panel_hover"] if hovered else C["panel_alt"]
            border = C["border"] if hovered else C["border_soft"]
            text_color = C["text"] if hovered else (205, 214, 218)

        if self.variant == "primary" and self.enabled:
            shadow = pygame.Surface(
                (rect.width + 12, rect.height + 14), pygame.SRCALPHA
            )
            pygame.draw.rect(
                shadow,
                (52, 211, 178, 38 if hovered else 24),
                (6, 8, rect.width, rect.height),
                border_radius=self.radius,
            )
            surface.blit(shadow, (rect.x - 6, rect.y - 6))

        if len(fill) < 4 or fill[3] > 0:
            draw_round_rect(
                surface,
                rect,
                fill,
                self.radius,
                border,
                1 if border else 0,
            )

        if focused and self.enabled:
            pygame.draw.rect(
                surface,
                C["accent"],
                rect.inflate(6, 6),
                width=2,
                border_radius=self.radius + 3,
            )

        size = self.font_size or max(13, min(17, rect.height // 2 - 2))
        font = fonts.get(size, bold=self.variant == "primary")
        text_image = font.render(self.label, True, text_color)
        gap = 8
        icon_size = int(size * 0.95)
        group_width = text_image.get_width()
        if self.icon:
            group_width += icon_size + gap
        start_x = rect.centerx - group_width // 2
        icon_center = None
        if self.icon:
            icon_center = (
                start_x + icon_size // 2,
                rect.centery,
            )
            draw_icon(
                surface,
                self.icon,
                icon_center,
                icon_size,
                text_color,
            )
            start_x += icon_size + gap
        text_rect = text_image.get_rect()
        text_rect.midleft = (start_x, rect.centery)
        surface.blit(text_image, text_rect)


def draw_icon(
    surface: pygame.Surface,
    name: str,
    center: tuple[int, int],
    size: int,
    color: tuple[int, ...],
    width: int = 2,
) -> None:
    """Draw a small, crisp line icon."""
    x, y = center
    half = size // 2
    if name == "play":
        pygame.draw.polygon(
            surface,
            color,
            [(x - half // 2, y - half), (x + half, y), (x - half // 2, y + half)],
        )
    elif name == "help":
        pygame.draw.circle(surface, color, center, half, width)
        font = pygame.font.Font(None, int(size * 1.2))
        glyph = font.render("?", True, color)
        surface.blit(glyph, glyph.get_rect(center=(x, y)))
    elif name == "exit":
        pygame.draw.line(surface, color, (x - half, y - half), (x - half, y + half), width)
        pygame.draw.line(surface, color, (x - half, y - half), (x + 1, y - half), width)
        pygame.draw.line(surface, color, (x - half, y + half), (x + 1, y + half), width)
        pygame.draw.line(surface, color, (x, y), (x + half, y), width)
        pygame.draw.line(surface, color, (x + half - 4, y - 4), (x + half, y), width)
        pygame.draw.line(surface, color, (x + half - 4, y + 4), (x + half, y), width)
    elif name == "undo":
        arc_rect = pygame.Rect(x - half, y - half, size, size)
        pygame.draw.arc(surface, color, arc_rect, math.radians(40), math.radians(300), width)
        pygame.draw.line(surface, color, (x - half + 1, y - 2), (x - half + 1, y - half + 2), width)
        pygame.draw.line(surface, color, (x - half + 1, y - 2), (x - 2, y - 4), width)
    elif name == "restart":
        arc_rect = pygame.Rect(x - half, y - half, size, size)
        pygame.draw.arc(surface, color, arc_rect, math.radians(45), math.radians(330), width)
        pygame.draw.line(surface, color, (x + half, y - half + 2), (x + half - 4, y - half + 1), width)
        pygame.draw.line(surface, color, (x + half, y - half + 2), (x + half - 1, y - 2), width)
    elif name == "menu":
        for offset in (-5, 0, 5):
            pygame.draw.line(
                surface, color, (x - half, y + offset), (x + half, y + offset), width
            )
    elif name == "close":
        pygame.draw.line(surface, color, (x - half, y - half), (x + half, y + half), width)
        pygame.draw.line(surface, color, (x + half, y - half), (x - half, y + half), width)
    elif name == "camera":
        rect = pygame.Rect(x - half, y - half + 2, size, size - 5)
        pygame.draw.rect(surface, color, rect, width, border_radius=3)
        pygame.draw.rect(
            surface, color, (x - half + 5, y - half - 1, 6, 4), width
        )
        pygame.draw.circle(surface, color, (x, y + 1), max(2, size // 5), width)
    elif name == "sound":
        pygame.draw.polygon(
            surface,
            color,
            [
                (x - half, y - 3),
                (x - half + 4, y - 3),
                (x + 1, y - half),
                (x + 1, y + half),
                (x - half + 4, y + 3),
                (x - half, y + 3),
            ],
        )
        pygame.draw.arc(
            surface,
            color,
            pygame.Rect(x, y - 7, 12, 14),
            math.radians(-60),
            math.radians(60),
            width,
        )
    elif name == "mute":
        pygame.draw.polygon(
            surface,
            color,
            [
                (x - half, y - 3),
                (x - half + 4, y - 3),
                (x + 1, y - half),
                (x + 1, y + half),
                (x - half + 4, y + 3),
                (x - half, y + 3),
            ],
        )
        pygame.draw.line(surface, color, (x + 3, y - 5), (x + half, y + 5), width)
        pygame.draw.line(surface, color, (x + half, y - 5), (x + 3, y + 5), width)
    elif name == "plus":
        pygame.draw.line(surface, color, (x - half, y), (x + half, y), width)
        pygame.draw.line(surface, color, (x, y - half), (x, y + half), width)
    elif name == "minus":
        pygame.draw.line(surface, color, (x - half, y), (x + half, y), width)
    elif name == "chevron_left":
        pygame.draw.line(surface, color, (x + 3, y - half), (x - 3, y), width)
        pygame.draw.line(surface, color, (x - 3, y), (x + 3, y + half), width)
    elif name == "chevron_right":
        pygame.draw.line(surface, color, (x - 3, y - half), (x + 3, y), width)
        pygame.draw.line(surface, color, (x + 3, y), (x - 3, y + half), width)
    elif name == "check":
        pygame.draw.lines(
            surface,
            color,
            False,
            [(x - half, y), (x - 2, y + half - 2), (x + half, y - half)],
            width,
        )


class IconButton(Button):
    """Square icon-only button with an accessible tooltip label."""

    def __init__(
        self,
        key: str,
        icon: str,
        rect: pygame.Rect,
        variant: str = "secondary",
        enabled: bool = True,
        radius: int = 12,
    ) -> None:
        super().__init__(
            key=key,
            label="",
            rect=rect,
            variant=variant,
            icon=icon,
            enabled=enabled,
            radius=radius,
        )

    def draw(
        self,
        surface: pygame.Surface,
        fonts: Fonts,
        hovered: bool = False,
        pressed: bool = False,
        focused: bool = False,
        time_seconds: float = 0.0,
    ) -> None:
        rect = self.rect.copy()
        if pressed and self.enabled:
            rect.y += 1
        if not self.enabled:
            fill, border, color = (24, 31, 37), (36, 45, 52), (80, 93, 102)
        elif self.variant == "primary":
            fill = lerp_color(C["accent"], (255, 255, 255), 0.1) if hovered else C["accent"]
            border = fill
            color = (7, 22, 20)
        elif self.variant == "ghost":
            fill = (27, 36, 43) if hovered else C["panel_alt"]
            border = (47, 60, 70) if hovered else C["border_soft"]
            color = C["text"] if hovered else C["text_muted"]
        else:
            fill = C["panel_hover"] if hovered else C["panel_alt"]
            border = C["border"] if hovered else C["border_soft"]
            color = C["text"] if hovered else (205, 214, 218)
        draw_round_rect(surface, rect, fill, self.radius, border, 1)
        if focused and self.enabled:
            pygame.draw.rect(
                surface,
                C["accent"],
                rect.inflate(6, 6),
                width=2,
                border_radius=self.radius + 3,
            )
        icon_size = max(14, min(22, rect.width - 18))
        draw_icon(surface, self.icon or "help", rect.center, icon_size, color)


def draw_tooltip(
    surface: pygame.Surface,
    fonts: Fonts,
    text: str,
    anchor: tuple[int, int],
    screen_rect: pygame.Rect,
) -> None:
    font = fonts.get(12)
    padding_x, padding_y = 9, 6
    image = font.render(text, True, C["text"])
    width = image.get_width() + padding_x * 2
    height = image.get_height() + padding_y * 2
    rect = pygame.Rect(anchor[0] - width // 2, anchor[1], width, height)
    rect.clamp_ip(screen_rect)
    draw_round_rect(surface, rect, (20, 27, 33), height // 2, C["border"], 1)
    surface.blit(image, image.get_rect(center=rect.center))


def draw_badge(
    surface: pygame.Surface,
    fonts: Fonts,
    text: str,
    center: tuple[int, int],
    fg: tuple[int, ...],
    bg: tuple[int, ...],
    font_size: int = 12,
) -> pygame.Rect:
    font = fonts.get(font_size, bold=True)
    image = font.render(text, True, fg)
    rect = pygame.Rect(
        0, 0, image.get_width() + 22, image.get_height() + 10
    )
    rect.center = center
    draw_round_rect(surface, rect, bg, rect.height // 2)
    surface.blit(image, image.get_rect(center=rect.center))
    return rect
