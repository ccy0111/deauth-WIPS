"""Windowing, rule scoring and deterministic state stabilization."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from math import floor
from typing import Iterable

from .config import DetectionConfig
from .models import DetectionResult, DetectionState, NormalizedEvent, Window
from .rules import RuleContext, RuleRegistry


@dataclass(slots=True)
class _GroupState:
    attack_streak: int = 0
    last_attack_output: float | None = None
    last_window_start: float | None = None


class Detector:
    """Pure detector: no file I/O, labels, datasets, metrics, or persistence."""

    def __init__(self, registry: RuleRegistry | None = None) -> None:
        self._registry = registry or RuleRegistry()

    def run(
        self,
        events: Iterable[NormalizedEvent],
        config: DetectionConfig,
        experiment_id: str,
    ) -> list[DetectionResult]:
        config.validate()
        if not experiment_id:
            raise ValueError("experiment_id must be non-empty")
        ordered = self._validate_order(tuple(events))
        windows = self._make_windows(ordered, config)
        states: dict[tuple[str, str], _GroupState] = defaultdict(_GroupState)
        return [
            self._evaluate(window, config, experiment_id, states)
            for window in windows
        ]

    @staticmethod
    def _validate_order(
        events: tuple[NormalizedEvent, ...],
    ) -> tuple[NormalizedEvent, ...]:
        last: dict[str, tuple[float, str]] = {}
        for event in events:
            key = (event.event_time, event.source_record_id)
            if event.source_id in last and key < last[event.source_id]:
                raise ValueError(
                    f"events for source {event.source_id!r} are not ordered by "
                    "event_time and source_record_id"
                )
            last[event.source_id] = key
        return events

    @staticmethod
    def _group_key(event: NormalizedEvent, fields: tuple[str, ...]) -> str:
        return "|".join(
            f"{field}={getattr(event, field) if getattr(event, field) is not None else '<null>'}"
            for field in fields
        )

    def _make_windows(
        self,
        events: tuple[NormalizedEvent, ...],
        config: DetectionConfig,
    ) -> tuple[Window, ...]:
        buckets: dict[tuple[str, str, float], list[NormalizedEvent]] = defaultdict(list)
        for event in events:
            group_key = self._group_key(event, config.group_fields)
            latest_index = floor(event.event_time / config.window_stride)
            overlap_count = int(config.window_size / config.window_stride) + 1
            for index in range(latest_index - overlap_count, latest_index + 1):
                start = index * config.window_stride
                if start <= event.event_time < start + config.window_size:
                    buckets[(event.source_id, group_key, start)].append(event)
        windows = [
            Window(source_id, group_key, start, start + config.window_size, tuple(items))
            for (source_id, group_key, start), items in buckets.items()
        ]
        return tuple(sorted(windows, key=lambda item: (item.source_id, item.start, item.group_key)))

    def _evaluate(
        self,
        window: Window,
        config: DetectionConfig,
        experiment_id: str,
        states: dict[tuple[str, str], _GroupState],
    ) -> DetectionResult:
        weighted_score = 0.0
        available_weight = 0.0
        activated: list[str] = []
        evidence: dict[str, dict[str, object]] = {}

        for rule_config in config.active_rules:
            rule = self._registry.get(rule_config.rule_id)
            if rule is None:
                if config.missing_rule_policy == "error":
                    raise ValueError(f"active rule is not registered: {rule_config.rule_id}")
                evidence[rule_config.rule_id] = {
                    "available": False,
                    "reason": "rule_not_registered",
                }
                continue
            outcome = rule.evaluate(window, RuleContext(rule_config.options))
            outcome.validate()
            evidence[rule_config.rule_id] = {
                "available": outcome.available,
                "score": outcome.score if outcome.available else None,
                "activated": outcome.activated,
                "values": dict(outcome.evidence),
                "reason": outcome.unavailable_reason,
            }
            if not outcome.available:
                continue
            available_weight += rule_config.weight
            weighted_score += outcome.score * rule_config.weight
            if outcome.activated:
                activated.append(rule_config.rule_id)

        score = weighted_score / available_weight if available_weight else 0.0
        state = self._stabilize(window, score, config, states)
        return DetectionResult(
            experiment_id=experiment_id,
            source_id=window.source_id,
            window_start=window.start,
            window_end=window.end,
            group_key=window.group_key,
            state=state,
            normalized_score=score,
            activated_rule_ids=tuple(activated),
            config_hash=config.config_hash,
            evidence=evidence,
        )

    @staticmethod
    def _stabilize(
        window: Window,
        score: float,
        config: DetectionConfig,
        states: dict[tuple[str, str], _GroupState],
    ) -> DetectionState:
        state = states[(window.source_id, window.group_key)]
        if (
            state.last_window_start is not None
            and window.start - state.last_window_start
            > config.window_stride + 1e-12
        ):
            state.attack_streak = 0
        state.last_window_start = window.start
        if score >= config.attack_threshold:
            state.attack_streak += 1
            persistent = state.attack_streak >= config.persistence_windows
            cooldown_complete = (
                state.last_attack_output is None
                or window.start - state.last_attack_output >= config.cooldown_seconds
            )
            if persistent and cooldown_complete:
                state.last_attack_output = window.start
                return DetectionState.ATTACK
            return DetectionState.WARNING

        state.attack_streak = 0
        if score >= config.warning_threshold:
            return DetectionState.WARNING
        return DetectionState.NORMAL
