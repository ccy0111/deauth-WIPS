"""Dataset-independent built-in rules for the detector core."""

from __future__ import annotations

from .models import Window
from .rules import RuleContext, RuleOutcome


DEAUTH_FRAME_TYPE = 0
DEAUTH_FRAME_SUBTYPE = 12


class DeauthBurstCountRule:
    """Score the largest deduplicated Deauthentication burst in one Window."""

    rule_id = "deauth.burst_count"

    @staticmethod
    def _signature(event: object) -> tuple[object, ...]:
        return (
            getattr(event, "sa"),
            getattr(event, "da"),
            getattr(event, "bssid"),
            getattr(event, "sequence_number"),
        )

    def evaluate(self, window: Window, context: RuleContext) -> RuleOutcome:
        deauth_events = sorted(
            (
                event for event in window.events
                if event.frame_type == DEAUTH_FRAME_TYPE
                and event.frame_subtype == DEAUTH_FRAME_SUBTYPE
            ),
            key=lambda event: (event.event_time, event.source_record_id),
        )
        last_seen: dict[tuple[object, ...], float] = {}
        deduplicated = []
        duplicate_retries = 0
        for event in deauth_events:
            signature = self._signature(event)
            previous_signature_time = last_seen.get(signature)
            if (
                event.retry is True
                and previous_signature_time is not None
                and event.event_time - previous_signature_time
                <= context.burst_gap_seconds
            ):
                duplicate_retries += 1
                last_seen[signature] = event.event_time
                continue
            last_seen[signature] = event.event_time
            deduplicated.append(event)

        maximum_burst = 0
        current_burst = 0
        previous_time: float | None = None
        for event in deduplicated:
            if (
                previous_time is None
                or event.event_time - previous_time <= context.burst_gap_seconds
            ):
                current_burst += 1
            else:
                maximum_burst = max(maximum_burst, current_burst)
                current_burst = 1
            previous_time = event.event_time
        maximum_burst = max(maximum_burst, current_burst)

        score = min(maximum_burst / context.deauth_count_threshold, 1.0)
        activated = maximum_burst > 0
        return RuleOutcome(
            available=True,
            score=score,
            activated=activated,
            evidence={
                "raw_deauth_count": len(deauth_events),
                "deduplicated_deauth_count": len(deduplicated),
                "duplicate_retry_count": duplicate_retries,
                "maximum_burst_count": maximum_burst,
                "deauth_count_threshold": context.deauth_count_threshold,
                "burst_gap_seconds": context.burst_gap_seconds,
            },
        )
