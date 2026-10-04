"""Window-local rules ported from the parameter tuner's Detector Core.

Only burst scoring and candidate classification belong here. System-level
attack confirmation is performed by the Event Handler.
"""

from __future__ import annotations

from collections import defaultdict

from contracts import (
    DetectionEvidence,
    DetectionResult,
    DetectionState,
    MISSING_GROUP_KEY,
    NormalizedEvent,
)

from .parameters import _Parameters


def classify_window(
    source_id: str,
    window_start: float,
    window_end: float,
    events: list[NormalizedEvent],
    params: _Parameters,
) -> list[DetectionResult]:
    # Python's stable sort preserves input FIFO order for equal event times.
    # Runtime record identifiers are identities, not chronological sort keys.
    events_by_group: dict[str, list[NormalizedEvent]] = defaultdict(list)
    for event in sorted(events, key=lambda item: item.event_time):
        group_key = event.bssid if event.bssid is not None else MISSING_GROUP_KEY
        events_by_group[group_key].append(event)

    results: list[DetectionResult] = []
    for group_key, group_events in events_by_group.items():
        deauth_events = [
            event
            for event in group_events
            if event.frame_type == 0 and event.frame_subtype == 12
        ]
        deduplicated = _deduplicate_retries(deauth_events)
        maximum = _maximum_burst_count(deduplicated, params.burst_gap_seconds)
        score = min(maximum / params.deauth_count_threshold, 1.0)
        if score < params.warning_threshold:
            state = DetectionState.NORMAL
        elif score < params.attack_threshold:
            state = DetectionState.WARNING
        else:
            state = DetectionState.ATTACK
        results.append(
            DetectionResult(
                source_id=source_id,
                window_start=window_start,
                window_end=window_end,
                group_key=group_key,
                state=state,
                score=score,
                evidence=DetectionEvidence(
                    raw_deauth_count=len(deauth_events),
                    deduplicated_deauth_count=len(deduplicated),
                    duplicate_retry_count=len(deauth_events) - len(deduplicated),
                    maximum_burst_count=maximum,
                ),
            )
        )
    return results


def _deduplicate_retries(events: list[NormalizedEvent]) -> list[NormalizedEvent]:
    seen_signatures: set[tuple[str, str, str, int]] = set()
    deduplicated: list[NormalizedEvent] = []
    for event in events:
        signature: tuple[str, str, str, int] | None = None
        if (
            event.sa is not None
            and event.da is not None
            and event.bssid is not None
            and event.sequence_number is not None
        ):
            signature = (event.sa, event.da, event.bssid, event.sequence_number)
        if event.retry is True and signature is not None and signature in seen_signatures:
            continue
        deduplicated.append(event)
        if signature is not None:
            seen_signatures.add(signature)
    return deduplicated


def _maximum_burst_count(
    events: list[NormalizedEvent], burst_gap_seconds: float
) -> int:
    if not events:
        return 0
    maximum = 1
    current = 1
    for previous, event in zip(events, events[1:]):
        if event.event_time - previous.event_time <= burst_gap_seconds:
            current += 1
            maximum = max(maximum, current)
        else:
            current = 1
    return maximum
