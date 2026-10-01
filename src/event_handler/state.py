"""Attack candidate aggregation and notification cooldown state."""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field

from contracts import DetectionResult, DetectionState


@dataclass(slots=True)
class SourceAttackState:
    """Runtime attack state for one capture source."""

    candidate_times: deque[float] = field(default_factory=deque)
    attack_active: bool = False
    last_notification_time: float | None = None
    last_candidate_time: float | None = None


@dataclass(frozen=True, slots=True)
class AttackDecision:
    """Actions required after accepting one ATTACK candidate."""

    first_confirmation: bool
    notification_due: bool


class AttackStateTracker:
    """Aggregate ATTACK candidates and manage notification cooldowns."""

    def __init__(
        self,
        *,
        attack_count_threshold: int = 1,
        candidate_interval: float = 1.0,
        notification_interval: float = 5.0,
    ) -> None:
        if (
            isinstance(attack_count_threshold, bool)
            or not isinstance(attack_count_threshold, int)
        ):
            raise TypeError("attack_count_threshold must be an integer")

        if attack_count_threshold < 1:
            raise ValueError(
                "attack_count_threshold must be greater than zero"
            )

        if candidate_interval <= 0:
            raise ValueError("candidate_interval must be greater than zero")

        if notification_interval <= 0:
            raise ValueError(
                "notification_interval must be greater than zero"
            )

        self._attack_count_threshold = attack_count_threshold
        self._candidate_interval = float(candidate_interval)
        self._notification_interval = float(notification_interval)

        # 명세에 따라 source_id 단위로 상태를 관리한다.
        self._states: dict[str, SourceAttackState] = defaultdict(
            SourceAttackState
        )

    def register_attack_candidate(
        self,
        result: DetectionResult,
    ) -> AttackDecision:
        """Accept one ATTACK result and return required actions."""

        if not isinstance(result, DetectionResult):
            raise TypeError("result must be a DetectionResult")

        if result.state is not DetectionState.ATTACK:
            raise ValueError("result must have ATTACK state")

        state = self._states[result.source_id]
        candidate_time = result.window_end

        if (
            state.last_candidate_time is not None
            and candidate_time < state.last_candidate_time
        ):
            raise ValueError(
                "ATTACK candidates must be processed in time order"
            )

        state.last_candidate_time = candidate_time

        minimum_time = candidate_time - self._candidate_interval

        while (
            state.candidate_times
            and state.candidate_times[0] < minimum_time
        ):
            state.candidate_times.popleft()

        state.candidate_times.append(candidate_time)

        confirmed = (
            len(state.candidate_times)
            >= self._attack_count_threshold
        )

        if not confirmed:
            return AttackDecision(
                first_confirmation=False,
                notification_due=False,
            )

        first_confirmation = not state.attack_active
        state.attack_active = True

        notification_due = (
            first_confirmation
            or state.last_notification_time is None
            or (
                candidate_time - state.last_notification_time
                >= self._notification_interval
            )
        )

        if notification_due:
            state.last_notification_time = candidate_time

        return AttackDecision(
            first_confirmation=first_confirmation,
            notification_due=notification_due,
        )

    def clear(self, source_id: str) -> None:
        """End the active attack state for one capture source."""

        if not isinstance(source_id, str) or not source_id:
            raise ValueError("source_id must be a non-empty string")

        self._states.pop(source_id, None)

    def is_attack_active(self, source_id: str) -> bool:
        """Return whether the source currently has an active attack."""

        state = self._states.get(source_id)
        return state is not None and state.attack_active