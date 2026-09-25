"""Immutable detector configuration and validation."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import hashlib
import json
from math import isfinite
from typing import Any, Mapping


@dataclass(frozen=True, slots=True)
class ActiveRuleConfig:
    rule_id: str
    weight: float = 1.0
    options: Mapping[str, Any] = field(default_factory=dict)

    def validate(self) -> None:
        if not self.rule_id:
            raise ValueError("rule_id must be non-empty")
        if not isfinite(self.weight) or self.weight <= 0:
            raise ValueError(f"rule {self.rule_id!r} weight must be finite and positive")


@dataclass(frozen=True, slots=True)
class DetectionConfig:
    config_schema_version: str
    dataset_split_version: str
    feature_set_version: str
    rule_set_version: str
    threshold_set_version: str
    window_size: float
    window_stride: float
    event_gap: float
    warning_threshold: float
    attack_threshold: float
    persistence_windows: int
    cooldown_seconds: float
    active_rules: tuple[ActiveRuleConfig, ...] = ()
    group_fields: tuple[str, ...] = ("bssid",)
    missing_rule_policy: str = "skip"
    late_event_policy: str = "reject"

    def validate(self) -> None:
        versions = (
            self.config_schema_version,
            self.dataset_split_version,
            self.feature_set_version,
            self.rule_set_version,
            self.threshold_set_version,
        )
        if any(not value for value in versions):
            raise ValueError("all version identifiers must be non-empty")
        for name in ("window_size", "window_stride", "event_gap"):
            value = getattr(self, name)
            if not isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be finite and positive")
        if self.window_stride > self.window_size:
            raise ValueError("window_stride must not exceed window_size")
        if self.event_gap < self.window_stride:
            raise ValueError("event_gap must be at least window_stride")
        if not 0 <= self.warning_threshold < self.attack_threshold <= 1:
            raise ValueError("thresholds must satisfy 0 <= warning < attack <= 1")
        if self.persistence_windows < 1:
            raise ValueError("persistence_windows must be at least one")
        if self.cooldown_seconds < 0 or (
            0 < self.cooldown_seconds < self.window_stride
        ):
            raise ValueError("cooldown must be zero or at least window_stride")
        if not self.group_fields:
            raise ValueError("group_fields must not be empty")
        allowed_fields = set(NORMALIZED_EVENT_FIELDS)
        unknown_fields = set(self.group_fields) - allowed_fields
        if unknown_fields:
            raise ValueError(f"unknown group fields: {sorted(unknown_fields)}")
        if self.missing_rule_policy not in {"skip", "error"}:
            raise ValueError("missing_rule_policy must be 'skip' or 'error'")
        if self.late_event_policy != "reject":
            raise ValueError("only deterministic late_event_policy='reject' is supported")
        ids = [rule.rule_id for rule in self.active_rules]
        if len(ids) != len(set(ids)):
            raise ValueError("active rule IDs must be unique")
        for rule in self.active_rules:
            rule.validate()

    def canonical_json(self) -> str:
        self.validate()
        return json.dumps(
            asdict(self), sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )

    @property
    def config_hash(self) -> str:
        return hashlib.sha256(self.canonical_json().encode("utf-8")).hexdigest()


NORMALIZED_EVENT_FIELDS = (
    "schema_version",
    "source_id",
    "source_record_id",
    "event_time",
    "frame_type",
    "frame_subtype",
    "sa",
    "da",
    "bssid",
    "ta",
    "ra",
    "sequence_number",
    "retry",
    "protected",
    "reason_code",
    "signal_dbm",
    "channel",
    "frequency",
)
