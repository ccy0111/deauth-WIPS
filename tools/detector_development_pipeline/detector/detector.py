"""Window-based deauthentication detector defined by the DDP contract."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from tools.detector_development_pipeline.models import (
    DetectionEvidence,
    DetectionResult,
    DetectionState,
    DetectorParams,
    NormalizedEvent,
)


ATTACK_COUNT_WINDOW_SECONDS = 1.0
MISSING_GROUP_KEY = "<missing>"


@dataclass(frozen=True, slots=True)
class _IntermediateResult:
    source_id: str
    window_start: float
    window_end: float
    group_key: str
    state: DetectionState
    score: float
    evidence: DetectionEvidence


def detect(
    events: Iterable[NormalizedEvent], params: DetectorParams
) -> list[DetectionResult]:
    """Detect deauthentication bursts in a finite normalized-event stream.

    Events are grouped by capture session. Each session's first event anchors its
    first window; only non-empty windows and groups present in a window produce
    results. The input contract promises chronological order, but sorting here
    also makes direct library calls deterministic.
    """

    events_by_source: dict[str, list[NormalizedEvent]] = defaultdict(list)
    source_order: list[str] = []
    for event in events:
        if event.source_id not in events_by_source:
            source_order.append(event.source_id)
        events_by_source[event.source_id].append(event)

    results: list[DetectionResult] = []
    for source_id in source_order:
        source_events = sorted(
            events_by_source[source_id],
            key=lambda event: (
                event.event_time,
                _source_record_sort_key(event.source_record_id),
            ),
        )
        results.extend(_detect_source(source_id, source_events, params))
    return results


def _source_record_sort_key(value: str) -> tuple[int, int | str]:
    try:
        return (0, int(value))
    except ValueError:
        return (1, value)


def _detect_source(
    source_id: str,
    events: list[NormalizedEvent],
    params: DetectorParams,
) -> list[DetectionResult]:
    if not events:
        return []

    source_results: list[DetectionResult] = []
    candidate_times: list[float] = []
    first_time = events[0].event_time
    last_time = events[-1].event_time
    event_times = [event.event_time for event in events]
    window_start = first_time

    while window_start <= last_time:
        window_end = window_start + params.window_size
        first_index = bisect_left(event_times, window_start)
        last_index = bisect_right(event_times, window_end)
        window_events = events[first_index:last_index]
        if window_events:
            intermediate = _classify_window(
                source_id, window_start, window_end, window_events, params
            )
            current_candidates = [
                result
                for result in intermediate
                if result.state is DetectionState.ATTACK
            ]
            candidate_times.extend(window_end for _ in current_candidates)
            lower_bound = window_end - ATTACK_COUNT_WINDOW_SECONDS
            candidate_times = [
                candidate_time
                for candidate_time in candidate_times
                if lower_bound <= candidate_time <= window_end
            ]
            confirm_attack = len(candidate_times) >= params.attack_count_threshold

            for result in intermediate:
                final_state = result.state
                if result.state is DetectionState.ATTACK and not confirm_attack:
                    final_state = DetectionState.WARNING
                source_results.append(
                    DetectionResult(
                        source_id=result.source_id,
                        window_start=result.window_start,
                        window_end=result.window_end,
                        group_key=result.group_key,
                        state=final_state,
                        score=result.score,
                        evidence=result.evidence,
                    )
                )
        window_start += params.window_stride

    return source_results


def _classify_window(
    source_id: str,
    window_start: float,
    window_end: float,
    events: list[NormalizedEvent],
    params: DetectorParams,
) -> list[_IntermediateResult]:
    events_by_group: dict[str, list[NormalizedEvent]] = defaultdict(list)
    group_order: list[str] = []
    for event in events:
        group_key = event.bssid if event.bssid is not None else MISSING_GROUP_KEY
        if group_key not in events_by_group:
            group_order.append(group_key)
        events_by_group[group_key].append(event)

    return [
        _classify_group(
            source_id,
            window_start,
            window_end,
            group_key,
            events_by_group[group_key],
            params,
        )
        for group_key in group_order
    ]


def _classify_group(
    source_id: str,
    window_start: float,
    window_end: float,
    group_key: str,
    events: list[NormalizedEvent],
    params: DetectorParams,
) -> _IntermediateResult:
    deauth_events = sorted(
        (
            event
            for event in events
            if event.frame_type == 0 and event.frame_subtype == 12
        ),
        key=lambda event: (event.event_time, event.source_record_id),
    )
    deduplicated = _deduplicate_retries(deauth_events)
    maximum_burst_count = _maximum_burst_count(
        deduplicated, params.burst_gap_seconds
    )
    raw_count = len(deauth_events)
    deduplicated_count = len(deduplicated)
    score = min(maximum_burst_count / params.deauth_count_threshold, 1.0)

    if score < params.warning_threshold:
        state = DetectionState.NORMAL
    elif score < params.attack_threshold:
        state = DetectionState.WARNING
    else:
        state = DetectionState.ATTACK

    return _IntermediateResult(
        source_id=source_id,
        window_start=window_start,
        window_end=window_end,
        group_key=group_key,
        state=state,
        score=score,
        evidence=DetectionEvidence(
            raw_deauth_count=raw_count,
            deduplicated_deauth_count=deduplicated_count,
            duplicate_retry_count=raw_count - deduplicated_count,
            maximum_burst_count=maximum_burst_count,
        ),
    )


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
