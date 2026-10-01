"""Validated per-instance snapshot of the shared runtime rule parameters."""

from __future__ import annotations

from dataclasses import dataclass
import math
from numbers import Real

from contracts import params


def _finite_number(name: str, value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(f"{name} must be a number")
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite")
    return float(value)


@dataclass(frozen=True, slots=True)
class _Parameters:
    window_size: float
    window_stride: float
    deauth_count_threshold: int
    burst_gap_seconds: float
    warning_threshold: float
    attack_threshold: float

    @classmethod
    def from_shared(cls) -> _Parameters:
        result = cls(
            window_size=params.WINDOW_SIZE,
            window_stride=params.WINDOW_STRIDE,
            deauth_count_threshold=params.DEAUTH_COUNT_THRESHOLD,
            burst_gap_seconds=params.BURST_GAP_SECONDS,
            warning_threshold=params.WARNING_THRESHOLD,
            attack_threshold=params.ATTACK_THRESHOLD,
        )
        for name in (
            "window_size", "window_stride", "burst_gap_seconds",
            "warning_threshold", "attack_threshold",
        ):
            _finite_number(name, getattr(result, name))
        if not 0 < result.window_stride <= result.window_size:
            raise ValueError("require 0 < window_stride <= window_size")
        if not 0 < result.burst_gap_seconds <= result.window_size:
            raise ValueError("require 0 < burst_gap_seconds <= window_size")
        if not 0 <= result.warning_threshold < result.attack_threshold <= 1:
            raise ValueError("require 0 <= warning_threshold < attack_threshold <= 1")
        if (
            isinstance(result.deauth_count_threshold, bool)
            or not isinstance(result.deauth_count_threshold, int)
            or result.deauth_count_threshold < 1
        ):
            raise ValueError("deauth_count_threshold must be a positive integer")
        return result
