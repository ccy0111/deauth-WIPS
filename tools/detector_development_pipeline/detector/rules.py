"""Plugin contract for rule implementations.

This module intentionally contains no attack-detection rules.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Protocol

from .models import Window


@dataclass(frozen=True, slots=True)
class RuleContext:
    options: Mapping[str, Any]
    deauth_count_threshold: int
    burst_gap_seconds: float


@dataclass(frozen=True, slots=True)
class RuleOutcome:
    available: bool
    score: float = 0.0
    activated: bool = False
    evidence: Mapping[str, Any] = field(default_factory=dict)
    unavailable_reason: str | None = None

    def validate(self) -> None:
        if self.available and not 0 <= self.score <= 1:
            raise ValueError("available rule score must be between zero and one")
        if not self.available and self.activated:
            raise ValueError("an unavailable rule cannot be activated")


class Rule(Protocol):
    @property
    def rule_id(self) -> str: ...

    def evaluate(self, window: Window, context: RuleContext) -> RuleOutcome: ...


class RuleRegistry:
    def __init__(self, rules: tuple[Rule, ...] = ()) -> None:
        self._rules: dict[str, Rule] = {}
        for rule in rules:
            self.register(rule)

    def register(self, rule: Rule) -> None:
        if not rule.rule_id:
            raise ValueError("rule_id must be non-empty")
        if rule.rule_id in self._rules:
            raise ValueError(f"duplicate rule: {rule.rule_id}")
        self._rules[rule.rule_id] = rule

    def get(self, rule_id: str) -> Rule | None:
        return self._rules.get(rule_id)
