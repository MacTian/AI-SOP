"""SOP state machine engine: tracks progress through SOP steps."""

import logging
import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from uuid import uuid4

from backend.sop.schema import SopDefinition, SopStep
from backend.extractor.event import SopEvent

logger = logging.getLogger(__name__)


class StepStatus(str, Enum):
    PENDING = "pending"
    ACTIVE = "active"
    COMPLETED = "completed"
    SKIPPED = "skipped"
    TIMEOUT = "timeout"
    ERROR = "error"


@dataclass(frozen=True)
class StepTransition:
    """An explicit state change for one SOP step."""

    sop_id: str
    camera_id: str
    step_id: str
    step_name: str
    previous_status: StepStatus
    new_status: StepStatus
    reason: str = "detected"
    source_event: SopEvent | None = field(
        default=None,
        repr=False,
        compare=False,
    )


class SopInstance:
    """Runtime state for a single SOP execution instance."""

    def __init__(
        self,
        definition: SopDefinition,
        strict_order: bool = False,
        camera_id: str = "default",
    ):
        self.definition = definition
        self.strict_order = strict_order
        self.camera_id = camera_id
        self.run_id = uuid4().hex
        self.current_step_index: int = 0
        self.step_statuses: dict[str, StepStatus] = {
            step.step_id: StepStatus.PENDING for step in definition.steps
        }
        self.started_at: float = time.time()
        self.completed_at: float | None = None
        self.finished_at: float | None = None
        self.outcome: str | None = None
        self._step_start_times: dict[str, float] = {}
        self._consecutive_hits: dict[str, int] = {
            step.step_id: 0 for step in definition.steps
        }

    @property
    def current_step(self) -> SopStep | None:
        if 0 <= self.current_step_index < len(self.definition.steps):
            return self.definition.steps[self.current_step_index]
        return None

    @property
    def is_complete(self) -> bool:
        return all(
            s in (StepStatus.COMPLETED, StepStatus.SKIPPED)
            for s in self.step_statuses.values()
        )

    @property
    def is_terminal(self) -> bool:
        return self.outcome is not None

    @property
    def progress(self) -> float:
        """Return progress as 0.0 to 1.0."""
        total = len(self.step_statuses)
        if total == 0:
            return 1.0
        done = sum(
            1 for s in self.step_statuses.values()
            if s in (StepStatus.COMPLETED, StepStatus.SKIPPED)
        )
        return done / total

    def start_step(self, step_id: str):
        """Mark a step as actively being performed."""
        if step_id in self.step_statuses:
            self.step_statuses[step_id] = StepStatus.ACTIVE
            self._step_start_times[step_id] = time.time()
            logger.info(f"SOP {self.definition.sop_id}: step {step_id} now ACTIVE")

    def complete_step(self, step_id: str):
        """Mark a step as completed and advance to next."""
        if step_id in self.step_statuses:
            self.step_statuses[step_id] = StepStatus.COMPLETED
            logger.info(f"SOP {self.definition.sop_id}: step {step_id} COMPLETED")
            self._advance()

    def _advance(self):
        """Move to the next pending step."""
        if self.outcome is not None:
            return
        for i, step in enumerate(self.definition.steps):
            if self.step_statuses[step.step_id] == StepStatus.PENDING:
                self.current_step_index = i
                self.start_step(step.step_id)
                return
        # Non-strict mode may have another step in flight; it is still work
        # remaining, so do not finalize the SOP yet.
        for i, step in enumerate(self.definition.steps):
            if self.step_statuses[step.step_id] == StepStatus.ACTIVE:
                self.current_step_index = i
                return
        # No pending or active steps: success requires every step done/skipped.
        self.current_step_index = len(self.definition.steps)
        self.finished_at = time.time()
        if self.is_complete:
            self.outcome = "completed"
            self.completed_at = self.finished_at
            logger.info(f"SOP {self.definition.sop_id} fully completed")
        else:
            self.outcome = "failed"
            self.completed_at = None
            logger.warning(
                f"SOP {self.definition.sop_id} finished with failed steps"
            )

    def advance(self):
        """Public wrapper: move on to the next pending step.

        Used after a step reached a terminal failure state (timeout/error), so a
        single missed step does not deadlock the whole SOP.
        """
        self._advance()

    def _expire_due_deadlines(self, now: float | None = None) -> list[StepTransition]:
        """Apply due deadlines without finalizing or advancing the instance."""
        if self.is_terminal:
            return []
        now = time.time() if now is None else now
        transitions: list[StepTransition] = []

        max_duration = self.definition.max_total_duration
        if max_duration > 0 and now - self.started_at > max_duration:
            for step in self.definition.steps:
                previous = self.step_statuses[step.step_id]
                if previous in (StepStatus.PENDING, StepStatus.ACTIVE):
                    self.step_statuses[step.step_id] = StepStatus.TIMEOUT
                    transitions.append(self._transition(
                        step.step_id,
                        previous,
                        StepStatus.TIMEOUT,
                        "max_total_duration",
                    ))
            self.current_step_index = len(self.definition.steps)
            self.outcome = "failed"
            self.finished_at = now
            self.completed_at = None
            logger.warning(
                f"SOP {self.definition.sop_id} exceeded max_total_duration"
            )
            return transitions

        for step in self.definition.steps:
            if self.step_statuses[step.step_id] == StepStatus.ACTIVE:
                start = self._step_start_times.get(step.step_id, self.started_at)
                if now - start >= step.timeout:
                    if step.is_optional:
                        new_status = StepStatus.SKIPPED
                        reason = "optional_timeout"
                        logger.info(
                            f"SOP {self.definition.sop_id}: optional step "
                            f"{step.step_id} SKIPPED after timeout"
                        )
                    else:
                        new_status = StepStatus.TIMEOUT
                        reason = "step_timeout"
                        logger.warning(
                            f"SOP {self.definition.sop_id}: step "
                            f"{step.step_id} TIMEOUT"
                        )
                    self.step_statuses[step.step_id] = new_status
                    transitions.append(self._transition(
                        step.step_id,
                        StepStatus.ACTIVE,
                        new_status,
                        reason,
                    ))
        return transitions

    def check_timeouts_detailed(self) -> list[StepTransition]:
        """Expire due timeouts, advance, and return explicit transitions."""
        transitions = self._expire_due_deadlines()
        if transitions and self.outcome is None:
            self._advance()
        return transitions

    def check_timeouts(self) -> list[str]:
        """Compatibility helper: return only timed-out (not skipped) step IDs."""
        return [
            transition.step_id
            for transition in self.check_timeouts_detailed()
            if transition.new_status is StepStatus.TIMEOUT
        ]

    def _get_confirm_frames(self, step_id: str) -> int:
        """Get the confirm_frames threshold for a step."""
        for step in self.definition.steps:
            if step.step_id == step_id:
                return step.rule.confirm_frames
        return 3  # fallback default

    def process_event(self, event: SopEvent) -> bool:
        """Process a detected event. Returns True if it changed state."""
        changed, _ = self.process_event_with_transition(event)
        return changed

    def process_event_with_transition(
        self,
        event: SopEvent,
    ) -> tuple[bool, StepTransition | None]:
        """Compatibility wrapper returning the first transition, if any.

        Callers that need every transition from one deadline sweep should use
        ``process_event_with_transitions``.
        """
        transitions = self.process_event_with_transitions(event)
        if not transitions:
            return False, None
        return True, transitions[0]

    def process_event_with_transitions(
        self,
        event: SopEvent,
    ) -> list[StepTransition]:
        """Process one detected event and return its explicit transitions.

        Hit-frame confirmation: an ACTIVE step only completes after
        `confirm_frames` consecutive matching detections.

        When strict_order is enabled, events for non-current steps are rejected
        to prevent operators from skipping ahead.

        Returns explicit StepTransition entries for persistence/publishing.
        Due deadlines are enforced before a hit is accepted, so a matching
        event arriving between periodic sweeps cannot revive an expired step.
        """
        deadline_transitions = self._expire_due_deadlines()
        if deadline_transitions:
            if self.outcome is None:
                self._advance()
            return deadline_transitions

        if event.sop_id != self.definition.sop_id:
            return []

        step_id = event.step_id
        if step_id not in self.step_statuses:
            return []

        # Strict order: reject events for steps that aren't the current one
        if self.strict_order and self.current_step:
            if step_id != self.current_step.step_id:
                logger.debug(
                    f"SOP {self.definition.sop_id}: strict_order rejecting "
                    f"event for {step_id} (current: {self.current_step.step_id})"
                )
                return []

        current_status = self.step_statuses[step_id]
        if current_status in (StepStatus.COMPLETED, StepStatus.SKIPPED):
            return []  # Already done

        if event.status == "detected":
            if current_status == StepStatus.PENDING:
                self.start_step(step_id)
                self._consecutive_hits[step_id] = 1
                return [
                    self._transition(
                        step_id,
                        current_status,
                        StepStatus.ACTIVE,
                        "detected",
                        source_event=event,
                    )
                ]
            elif current_status == StepStatus.ACTIVE:
                self._consecutive_hits[step_id] += 1
                confirm_needed = self._get_confirm_frames(step_id)
                if self._consecutive_hits[step_id] >= confirm_needed:
                    self.complete_step(step_id)
                    return [
                        self._transition(
                            step_id,
                            current_status,
                            StepStatus.COMPLETED,
                            "confirmed",
                            source_event=event,
                        )
                    ]
                else:
                    logger.debug(
                        f"SOP {self.definition.sop_id}: step {step_id} hit "
                        f"{self._consecutive_hits[step_id]}/{confirm_needed}"
                    )
                    return []

        return []

    def _transition(
        self,
        step_id: str,
        previous_status: StepStatus,
        new_status: StepStatus,
        reason: str,
        *,
        source_event: SopEvent | None = None,
    ) -> StepTransition:
        step = next(
            (item for item in self.definition.steps
             if item.step_id == step_id),
            None,
        )
        return StepTransition(
            sop_id=self.definition.sop_id,
            camera_id=self.camera_id,
            step_id=step_id,
            step_name=step.name if step else step_id,
            previous_status=previous_status,
            new_status=new_status,
            reason=reason,
            source_event=source_event,
        )

    def reset_step_hits(self, step_id: str):
        """Reset consecutive hit counter for a step (e.g. on missed detection)."""
        if step_id in self._consecutive_hits:
            self._consecutive_hits[step_id] = 0

    def get_state_dict(self) -> dict:
        """Return serializable state snapshot."""
        # Build per-step hit progress info
        step_hit_progress = {}
        for step in self.definition.steps:
            sid = step.step_id
            confirm = step.rule.confirm_frames
            step_hit_progress[sid] = {
                "hits": self._consecutive_hits.get(sid, 0),
                "required": confirm,
            }

        return {
            "sop_id": self.definition.sop_id,
            "sop_name": self.definition.name,
            "camera_id": self.camera_id,
            "current_step_index": self.current_step_index,
            "current_step_name": self.current_step.name if self.current_step else None,
            "step_statuses": {k: v.value for k, v in self.step_statuses.items()},
            "step_hit_progress": step_hit_progress,
            "progress": round(self.progress, 3),
            "is_complete": self.is_complete,
            "is_terminal": self.is_terminal,
            "outcome": self.outcome,
            "elapsed_time": round(
                (self.finished_at or time.time()) - self.started_at,
                1,
            ),
        }


class StateMachineEngine:
    """Manages multiple SOP execution instances."""

    def __init__(self, strict_order: bool = False):
        self._instances: dict[tuple[str, str], SopInstance] = {}
        self._strict_order = strict_order
        self._lock = threading.RLock()

    @staticmethod
    def _key(camera_id: str, sop_id: str) -> tuple[str, str]:
        return str(camera_id), sop_id

    def start_sop(
        self,
        definition: SopDefinition,
        camera_id: str = "default",
    ) -> SopInstance:
        """Start a new SOP execution instance."""
        with self._lock:
            instance = SopInstance(
                definition,
                strict_order=self._strict_order,
                camera_id=str(camera_id),
            )
            # Auto-start first step
            if definition.steps:
                first_step_id = definition.steps[0].step_id
                instance.start_step(first_step_id)
            self._instances[self._key(camera_id, definition.sop_id)] = instance
            logger.info(
                f"Started SOP instance: {definition.sop_id} on camera {camera_id}"
            )
            return instance

    def stop_sop(self, sop_id: str, camera_id: str | None = None):
        """Stop one camera's SOP instance, or all instances for the SOP."""
        with self._lock:
            if camera_id is None:
                keys = [key for key in self._instances if key[1] == sop_id]
            else:
                keys = [self._key(camera_id, sop_id)]
            for key in keys:
                self._instances.pop(key, None)
            logger.info(
                f"Stopped SOP instance: {sop_id} camera={camera_id or '*'}"
            )

    def get_instance(
        self,
        sop_id: str,
        camera_id: str = "default",
    ) -> SopInstance | None:
        with self._lock:
            return self._instances.get(self._key(camera_id, sop_id))

    def get_all_states(self, camera_id: str | None = None) -> list[dict]:
        """Return state dicts for all active SOP instances."""
        with self._lock:
            instances = list(self._instances.values())
            if camera_id is not None:
                instances = [
                    inst for inst in instances
                    if inst.camera_id == str(camera_id)
                ]
            return [inst.get_state_dict() for inst in instances]

    def process_event(self, event: SopEvent) -> bool:
        """Route an event to the appropriate SOP instance."""
        with self._lock:
            instance = self._instances.get(
                self._key(event.camera_id, event.sop_id)
            )
            if instance:
                return instance.process_event(event)
            return False

    def process_frame(
        self,
        camera_id: str,
        sop_id: str,
        events: list[SopEvent],
    ) -> dict[str, bool]:
        """Process one frame and return the legacy per-step change mapping."""
        changes, _ = self.process_frame_with_transitions(
            camera_id,
            sop_id,
            events,
        )
        return changes

    def process_frame_with_transitions(
        self,
        camera_id: str,
        sop_id: str,
        events: list[SopEvent],
    ) -> tuple[dict[str, bool], list[StepTransition]]:
        """Process one detection frame and reset active steps without a hit."""
        with self._lock:
            instance = self._instances.get(self._key(camera_id, sop_id))
            if instance is None:
                return {}, []

            detected_steps = {
                event.step_id
                for event in events
                if event.status == "detected"
            }
            for step_id, status in instance.step_statuses.items():
                if (
                    status == StepStatus.ACTIVE
                    and step_id not in detected_steps
                ):
                    instance.reset_step_hits(step_id)

            changes: dict[str, bool] = {}
            transitions: list[StepTransition] = []
            for event in events:
                event_transitions = instance.process_event_with_transitions(event)
                changed = bool(event_transitions)
                changes[event.step_id] = changed
                transitions.extend(event_transitions)
            return changes, transitions

    def check_all_timeouts(self) -> dict[str, list[str]]:
        """Compatibility helper: timeout step IDs grouped by instance."""
        result: dict[str, list[str]] = {}
        for transition, instance in self.check_all_timeouts_detailed():
            if transition.new_status is not StepStatus.TIMEOUT:
                continue
            key = (
                transition.sop_id
                if instance.camera_id == "default"
                else f"{instance.camera_id}:{transition.sop_id}"
            )
            result.setdefault(key, []).append(transition.step_id)
        return result

    def check_all_timeouts_detailed(
        self,
    ) -> list[tuple[StepTransition, SopInstance]]:
        """Expire all due instances and return (transition, instance) pairs."""
        emitted: list[tuple[StepTransition, SopInstance]] = []
        with self._lock:
            for instance in list(self._instances.values()):
                transitions = instance.check_timeouts_detailed()
                if not transitions:
                    continue
                emitted.extend(
                    (transition, instance)
                    for transition in transitions
                )
        return emitted
