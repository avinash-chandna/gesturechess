"""Small procedural sound effects (no audio files required)."""

from __future__ import annotations

import math

import numpy as np
import pygame

from ..config import SOUND_ENABLED, SOUND_VOLUME


class SoundManager:
    """Generates short sounds with NumPy and plays them through Pygame."""

    def __init__(self, enabled: bool = SOUND_ENABLED) -> None:
        self.enabled = enabled
        self.available = False
        self._sounds: dict[str, pygame.mixer.Sound] = {}
        self._sample_rate = 44100
        self._channels = 2

        try:
            if pygame.mixer.get_init() is None:
                pygame.mixer.init(
                    frequency=44100, size=-16, channels=2, buffer=512
                )
            init = pygame.mixer.get_init()
            if init:
                self._sample_rate, _, self._channels = init
                self._channels = int(self._channels)
                self._build_sounds()
                self.available = True
        except Exception:
            self.available = False

    @property
    def is_on(self) -> bool:
        return bool(self.enabled and self.available)

    def toggle(self) -> bool:
        self.enabled = not self.enabled
        return self.is_on

    def play(self, name: str) -> None:
        if not self.is_on:
            return
        sound = self._sounds.get(name)
        if sound is not None:
            try:
                sound.play()
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Synthesis
    # ------------------------------------------------------------------
    def _build_sounds(self) -> None:
        self._sounds = {
            "click": self._make(self._click()),
            "move": self._make(self._move()),
            "capture": self._make(self._capture()),
            "check": self._make(self._check()),
            "game_over": self._make(self._game_over()),
            "undo": self._make(self._undo()),
            "error": self._make(self._error()),
            "start": self._make(self._start()),
        }

    def _make(self, samples: np.ndarray) -> pygame.mixer.Sound:
        samples = np.clip(samples, -1.0, 1.0)
        pcm = (samples * 32767).astype(np.int16)
        if self._channels == 2:
            pcm = np.column_stack((pcm, pcm))
        sound = pygame.sndarray.make_sound(np.ascontiguousarray(pcm))
        sound.set_volume(SOUND_VOLUME)
        return sound

    def _time(self, duration: float) -> np.ndarray:
        return np.linspace(
            0.0, duration, int(self._sample_rate * duration), endpoint=False
        )

    def _sine(
        self,
        frequency: float,
        duration: float,
        volume: float = 1.0,
        decay: float = 12.0,
    ) -> np.ndarray:
        t = self._time(duration)
        envelope = np.exp(-decay * t)
        return np.sin(2 * math.pi * frequency * t) * envelope * volume

    def _sweep(
        self,
        start_frequency: float,
        end_frequency: float,
        duration: float,
        volume: float = 1.0,
        decay: float = 12.0,
    ) -> np.ndarray:
        t = self._time(duration)
        frequencies = np.linspace(start_frequency, end_frequency, len(t))
        phase = 2 * math.pi * np.cumsum(frequencies) / self._sample_rate
        envelope = np.exp(-decay * t)
        return np.sin(phase) * envelope * volume

    def _click(self) -> np.ndarray:
        return self._sine(980, 0.035, 0.18, decay=80)

    def _move(self) -> np.ndarray:
        duration = 0.10
        t = self._time(duration)
        noise = np.random.default_rng(7).normal(0, 1, len(t))
        noise *= np.exp(-55 * t) * 0.045
        tone = self._sweep(290, 165, duration, 0.42, decay=28)
        return tone + noise

    def _capture(self) -> np.ndarray:
        duration = 0.17
        t = self._time(duration)
        rng = np.random.default_rng(21)
        noise = rng.normal(0, 1, len(t)) * np.exp(-24 * t) * 0.11
        low = self._sweep(130, 65, duration, 0.55, decay=18)
        return low + noise

    def _check(self) -> np.ndarray:
        first = self._sine(660, 0.14, 0.26, decay=12)
        second = self._sine(990, 0.22, 0.22, decay=10)
        gap = np.zeros(int(self._sample_rate * 0.06))
        return np.concatenate((first, gap, second))

    def _game_over(self) -> np.ndarray:
        duration = 0.85
        t = self._time(duration)
        chord = (
            np.sin(2 * math.pi * 392 * t)
            + 0.8 * np.sin(2 * math.pi * 494 * t)
            + 0.7 * np.sin(2 * math.pi * 587 * t)
        )
        envelope = np.exp(-3.2 * t) * 0.19
        return chord * envelope

    def _undo(self) -> np.ndarray:
        return self._sweep(560, 340, 0.12, 0.18, decay=20)

    def _error(self) -> np.ndarray:
        t = self._time(0.14)
        envelope = np.minimum(1.0, t * 50) * np.exp(-9 * t)
        return np.sign(np.sin(2 * math.pi * 135 * t)) * envelope * 0.14

    def _start(self) -> np.ndarray:
        first = self._sine(523, 0.12, 0.2, decay=10)
        second = self._sine(784, 0.22, 0.16, decay=8)
        gap = np.zeros(int(self._sample_rate * 0.02))
        return np.concatenate((first, gap, second))
