"""Dataset-independent rule detector core."""

from .config import ActiveRuleConfig, DetectionConfig
from .detector import Detector
from .models import DetectionResult, NormalizedEvent, Window
from .rules import Rule, RuleContext, RuleOutcome, RuleRegistry

__all__ = [
    "ActiveRuleConfig",
    "DetectionConfig",
    "DetectionResult",
    "Detector",
    "NormalizedEvent",
    "Rule",
    "RuleContext",
    "RuleOutcome",
    "RuleRegistry",
    "Window",
]
