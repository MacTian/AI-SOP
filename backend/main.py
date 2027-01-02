"""FastAPI application entry point."""

import asyncio
import hashlib
import logging
import time
import numpy as np
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from pathlib import Path
from sqlalchemy import func

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from backend.config import settings
from backend.maintenance import disk_usage_report, run_retention
from backend.security_headers import SecurityHeadersMiddleware
from backend.request_logging import RequestLoggingMiddleware
from backend.version import __version__
from backend.camera.capture import CameraCapture
from backend.camera.multi_camera import MultiCameraManager
from backend.camera.preprocessor import ImagePreprocessor
from backend.inference.factory import create_detector
from backend.inference.engine import InferenceEngine
from backend.inference.model_manager import ModelManager
from backend.extractor.rule_engine import RuleEngine
from backend.extractor.event import SopEvent
from backend.sop.state_machine import StateMachineEngine, StepStatus
from backend.sop.sop_manager import SopManager
from backend.sop.bindings import BindingManager
from backend.sop.state_store import SopStateStore
from backend.alert.manager import AlertManager
from backend.alert.store import AlertStore
from backend.training.session import TrainingSession
from backend.training.analyzer import StepAnalyzer
from backend.inference.lstm_trainer import LstmTrainer
from backend.inference.hand_extractor import HandExtractor
from backend.inference.gesture_classifier import GestureClassifier
from backend.inference.gesture_runtime import HandGestureRuntime
from backend.inference.feature_fusion import fuse_features
from backend.inference.hand_extractor import TOTAL_HAND_FEATURE_SIZE
from backend.inference.temporal_runtime import TemporalPrediction, TemporalRuntime
from backend.inference.health import build_inference_health
from backend.models.database import init_db, SessionLocal
from backend.models.record import OperationRecord
from backend.models.sop_run import SopRun
from backend.models.bridge_consumer import BridgeConsumer
from backend.models.integration_ack import IntegrationAck
from backend.integrations.health import build_integration_health
from backend.observability.metrics import metrics
from backend.integrations.events import EventDispatcher, build_event_dispatcher
from backend.integrations.outbox import (
    OutboxWorker,
    enqueue_outbox,
    record_outbox_store_failure,
)
from backend.integrations.dead_letter import DeadLetterStore

# Import routers
from backend.api.ws import (
    router as ws_router,
    heartbeat_loop,
    broadcast_event,
    queue_broadcast,
    start_broadcast_worker,
    stop_broadcast_worker,
)
from backend.api.sop import router as sop_router
from backend.api.alert_config import router as alert_config_router
from backend.api.stats import router as stats_router
from backend.api.training import router as training_router
from backend.api import monitor as monitor_api
from backend.api import video as video_api
from backend.api import alert_config as alert_config_api
from backend.api import training as training_api
from backend.api.video_analysis import router as video_analysis_router
from backend.api import video_analysis as video_analysis_api
from backend.api.auth import router as auth_router, users_router
from backend.api.audit import router as audit_router
from backend.api.labeling import router as labeling_router
from backend.api.yolo_training import router as yolo_training_router
from backend.api.bindings import router as bindings_router
from backend.api import bindings as bindings_api
from backend.api.integrations import router as integrations_router
from backend.api import integrations as integrations_api
from backend.api.maintenance import router as maintenance_router
from backend.observability.api import router as observability_router
from backend.api import yolo_training as yolo_training_api

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Shared components (initialized in lifespan)
camera: CameraCapture | None = None
inference_engine: InferenceEngine | None = None
detector = None
model_manager: ModelManager | None = None
multi_camera: MultiCameraManager | None = None
state_machine: StateMachineEngine | None = None
alert_manager: AlertManager | None = None
rule_engine: RuleEngine | None = None
event_dispatcher: EventDispatcher = EventDispatcher([])
dead_letter_store: DeadLetterStore | None = None
outbox_worker: OutboxWorker | None = None

# Event loop captured during startup, used to broadcast from worker threads
_loop: asyncio.AbstractEventLoop | None = None
# Background supervisors (kept as module attributes so tests can inspect them)
_heartbeat_task: asyncio.Task | None = None
_timeout_task: asyncio.Task | None = None
_retention_task: asyncio.Task | None = None


def _load_sop_rules(sop_mgr: SopManager, rules: RuleEngine):
    """Load all SOP definitions into the rule engine."""
    for sop_meta in sop_mgr.list_sops():
        try:
            sop = sop_mgr.load(sop_meta["sop_id"])
            step_rules = [
                {
                    "step_id": step.step_id,
                    "step_name": step.name,
                    "expected_objects": step.rule.expected_objects,
                    "expected_gestures": step.rule.expected_gestures,
                    "expected_actions": step.rule.expected_actions,
                    "min_confidence": step.rule.min_confidence,
                    "required_count": step.rule.required_count,
                }
                for step in sop.steps
            ]
            rules.load_rules(sop.sop_id, step_rules)
        except Exception as e:
            logger.warning(f"Failed to load rules for {sop_meta['sop_id']}: {e}")


def _save_record(
    event,
    screenshot_path=None,
    outbox_messages: list[tuple[str, dict]] | None = None,
) -> bool:
    """Persist an event and its outbox messages in one transaction."""
    db = SessionLocal()
    try:
        record = OperationRecord(
            camera_id=event.camera_id,
            sop_id=event.sop_id,
            step_id=event.step_id,
            step_name=event.step_name,
            status=event.status,
            confidence=event.confidence,
            details=event.details,
            screenshot_path=screenshot_path,
            timestamp=event.timestamp,
        )
        db.add(record)
        for event_type, payload in outbox_messages or []:
            outbox_payload = dict(payload)
            outbox_payload.setdefault("event_id", event.event_id)
            enqueue_outbox(
                db,
                event_id=event.event_id,
                event_type=event_type,
                payload=outbox_payload,
            )
        db.commit()
        return True
    except Exception as e:
        db.rollback()
        record_outbox_store_failure(str(e))
        logger.error(f"Failed to save record: {e}")
        return False
    finally:
        db.close()


def _persist_sop_run(instance) -> bool:
    """Persist one terminal SOP instance outcome, idempotently by run_id."""
    if not getattr(instance, "is_terminal", False):
        return False
    db = SessionLocal()
    try:
        existing = (
            db.query(SopRun.id)
            .filter(SopRun.run_id == instance.run_id)
            .first()
        )
        if existing is not None:
            return False
        definition_json = instance.definition.model_dump_json()
        finished_epoch = instance.finished_at or time.time()
        db.add(SopRun(
            run_id=instance.run_id,
            sop_id=instance.definition.sop_id,
            camera_id=str(instance.camera_id),
            outcome=instance.outcome,
            definition_version=instance.definition.version,
            definition_hash=hashlib.sha256(
                definition_json.encode("utf-8")
            ).hexdigest(),
            started_at=datetime.fromtimestamp(
                instance.started_at,
                tz=timezone.utc,
            ),
            finished_at=datetime.fromtimestamp(
                finished_epoch,
                tz=timezone.utc,
            ),
            completed_at=(
                datetime.fromtimestamp(
                    instance.completed_at,
                    tz=timezone.utc,
                )
                if instance.completed_at is not None
                else None
            ),
            total_steps=len(instance.definition.steps),
            completed_step_count=sum(
                1
                for status in instance.step_statuses.values()
                if status.value == "completed"
            ),
            skipped_step_count=sum(
                1
                for status in instance.step_statuses.values()
                if status.value == "skipped"
            ),
            failed_step_ids=[
                step_id
                for step_id, status in instance.step_statuses.items()
                if status.value in {"timeout", "error"}
            ],
        ))
        db.commit()
        return True
    except Exception:
        db.rollback()
        logger.exception(
            "Failed to persist terminal SOP run %s",
            instance.run_id,
        )
        return False
    finally:
        db.close()


def _transition_event(
    event: SopEvent | None,
    transition,
    *,
    timeout_seconds: int | None = None,
) -> SopEvent:
    """Build the persistable/publishable event for one state transition."""
    details = dict(event.details or {}) if event is not None else {}
    details["transition"] = {
        "from": transition.previous_status.value,
        "to": transition.new_status.value,
        "reason": transition.reason,
    }
    if event is not None:
        details["source_event_id"] = event.event_id
    if timeout_seconds is not None:
        details["timeout"] = timeout_seconds
    timestamp_kwargs = (
        {"timestamp": event.timestamp}
        if event is not None
        else {}
    )
    effective = SopEvent(
        sop_id=transition.sop_id,
        step_id=transition.step_id,
        step_name=transition.step_name,
        status=transition.new_status.value,
        confidence=event.confidence if event is not None else 0.0,
        details=details,
        camera_id=transition.camera_id,
        **timestamp_kwargs,
    )
    effective.details["event_id"] = effective.event_id
    return effective


def sync_sop_instances(
    state_machine,
    sops,
    camera_ids,
    bindings=None,
) -> None:
    """Ensure active cameras have only their explicitly bound SOP instances."""
    active_cameras = {str(camera_id) for camera_id in camera_ids}
    if bindings is None:
        desired = {
            (camera_id, sop_id)
            for camera_id in active_cameras
            for sop_id in sops
        }
    else:
        desired = {
            (str(binding.camera_id), binding.sop_id)
            for binding in bindings
            if (
                str(binding.camera_id) in active_cameras
                and binding.sop_id in sops
            )
        }
    existing = {
        (state["camera_id"], state["sop_id"])
        for state in state_machine.get_all_states()
    }

    for camera_id, sop_id in existing - desired:
        state_machine.stop_sop(sop_id, camera_id=camera_id)

    for camera_id, sop_id in desired - existing:
        state_machine.start_sop(sops[sop_id], camera_id=camera_id)

    for camera_id, sop_id in desired & existing:
        instance = state_machine.get_instance(sop_id, camera_id=camera_id)
        if instance is not None and instance.definition != sops[sop_id]:
            state_machine.start_sop(sops[sop_id], camera_id=camera_id)


def restart_demo_sop_if_complete(
    state_machine,
    sops,
    camera_id: str,
    sop_id: str,
    *,
    demo_mode: bool,
    repeat_demo_sop: bool,
    repeat_delay_seconds: float = 3.0,
    now: float | None = None,
) -> bool:
    """Restart a completed demo SOP after a visible completion pause."""
    if not (demo_mode and repeat_demo_sop):
        return False
    instance = state_machine.get_instance(sop_id, camera_id=camera_id)
    if instance is None or not instance.is_complete:
        return False
    if instance.completed_at is None:
        return False
    current_time = time.time() if now is None else now
    if current_time - instance.completed_at < max(repeat_delay_seconds, 0.0):
        return False
    definition = sops.get(sop_id)
    if definition is None:
        return False
    state_machine.start_sop(definition, camera_id=camera_id)
    _broadcast(
        "sop_state",
        {
            "sop_id": sop_id,
            "camera_id": camera_id,
            "status": "restarted",
        },
    )
    logger.info("Restarted demo SOP %s on camera %s", sop_id, camera_id)
    return True


def _broadcast(event_type: str, payload: dict):
    """Queue a WebSocket broadcast from any thread."""
    queue_broadcast(event_type, payload)


def _alert_payload(alert) -> dict:
    """Serialize an Alert for WebSocket delivery."""
    return {
        "alert_id": alert.alert_id,
        "level": alert.level,
        "sop_id": alert.sop_id,
        "step_id": alert.step_id,
        "step_name": alert.step_name,
        "camera_id": alert.camera_id,
        "message": alert.message,
        "timestamp": alert.timestamp.isoformat(),
    }


def _process_timeouts() -> list[tuple[SopEvent, object]]:
    """Scan active SOP instances and turn timed-out steps into real events.

    Returns a list of (event, alert) pairs that were emitted. Separated from the
    background loop so it can be exercised directly by tests.
    """
    if state_machine is None:
        return []

    emitted: list[tuple[SopEvent, object]] = []
    terminal_instances: dict[str, object] = {}
    for transition, instance in state_machine.check_all_timeouts_detailed():
        steps_by_id = {step.step_id: step for step in instance.definition.steps}
        step = steps_by_id.get(transition.step_id)
        status = transition.new_status.value
        event = _transition_event(
            None,
            transition,
            timeout_seconds=step.timeout if step else None,
        )
        alert = alert_manager.process_event(event) if alert_manager else None
        metrics.record_event(transition.camera_id, event.status)
        outbox_messages = [("sop_event", {
            **event.to_dict(),
            "state_changed": True,
            "step_status": status,
        })]
        if alert:
            outbox_messages.append(("alert", _alert_payload(alert)))
        _save_record(event, outbox_messages=outbox_messages)
        emitted.append((event, alert))
        if instance.is_terminal:
            terminal_instances[instance.run_id] = instance

    for instance in terminal_instances.values():
        _persist_sop_run(instance)
    return emitted


async def timeout_loop(interval: float):
    """Periodically check every active SOP for timed-out steps."""
    while True:
        await asyncio.sleep(interval)
        try:
            for event, alert in _process_timeouts():
                await broadcast_event("sop_event", event.to_dict())
                if alert:
                    await broadcast_event("alert", _alert_payload(alert))
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Timeout sweep failed")


async def retention_loop(interval: float):
    """Periodically delete expired records and orphaned screenshots."""
    while True:
        try:
            await run_in_threadpool(run_retention, SessionLocal)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Retention cleanup failed")
        await asyncio.sleep(max(1.0, float(interval)))


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown lifecycle."""
    global camera, inference_engine, detector, model_manager
    global multi_camera, state_machine
    global alert_manager, rule_engine, event_dispatcher, dead_letter_store
    global outbox_worker
    global _loop, _heartbeat_task, _timeout_task, _retention_task

    logger.info("Starting AI SOP Monitor...")

    # Capture the running loop so worker threads can schedule broadcasts
    _loop = asyncio.get_running_loop()

    # Initialize database
    init_db()

    # Initialize components
    camera = CameraCapture()
    detector = create_detector()
    inference_engine = InferenceEngine(camera, detector)
    model_manager = ModelManager(lambda: create_detector())
    model_manager.set_current_detector(detector)
    yolo_training_api.set_model_manager(model_manager)
    state_machine = StateMachineEngine(strict_order=settings.strict_order)
    sop_state_store = SopStateStore(settings.state_path)
    state_machine.set_on_change(sop_state_store.save)
    alert_manager = AlertManager(store=AlertStore(SessionLocal))
    rule_engine = RuleEngine()
    dead_letter_store = DeadLetterStore(settings.dead_letter_path)
    event_dispatcher = build_event_dispatcher(
        settings,
        dead_letter_store=dead_letter_store,
    )
    outbox_worker = OutboxWorker(
        event_dispatcher,
        SessionLocal,
        max_attempts=settings.event_max_attempts,
        retry_base_seconds=settings.event_retry_base_seconds,
        retry_max_seconds=settings.event_retry_max_seconds,
        poll_interval=settings.outbox_poll_interval_seconds,
        dead_letter_store=dead_letter_store,
    )
    outbox_worker.start()
    integrations_api.set_dependencies(event_dispatcher, dead_letter_store)
    sop_manager = SopManager()
    binding_manager = BindingManager(settings.bindings_path)
    training_session = TrainingSession()
    step_analyzer = StepAnalyzer()
    lstm_trainer = LstmTrainer()
    temporal_runtime = TemporalRuntime(
        model_path=settings.lstm_model_path,
        min_confidence=settings.lstm_min_confidence,
    )

    # Hand gesture recognition (graceful fallback if MediaPipe unavailable)
    hand_extractor = HandExtractor()
    gesture_classifier = GestureClassifier()
    try:
        hand_extractor.load_model()
        logger.info("Hand gesture recognition enabled")
    except Exception as e:
        logger.warning(f"Hand gesture recognition disabled: {e}")
    gesture_runtime = HandGestureRuntime(
        hand_extractor,
        gesture_classifier,
    )

    # Load SOP rules into rule engine
    _load_sop_rules(sop_manager, rule_engine)

    # Wire up API modules
    monitor_api.set_state_machine(state_machine)
    monitor_api.set_alert_manager(alert_manager)
    alert_config_api.set_alert_manager(alert_manager)
    video_api.set_capture(camera)
    video_api.set_preprocessor(inference_engine.preprocessor)
    video_api.set_inference_engine(inference_engine)
    video_api.set_multi_camera(multi_camera)
    training_api.set_session(training_session)
    training_api.set_analyzer(step_analyzer)
    training_api.set_sop_manager(sop_manager)
    training_api.set_lstm_trainer(lstm_trainer)
    bindings_api.set_manager(binding_manager)

    # Wire up video analysis API
    video_analysis_api.set_detector(detector)
    video_analysis_api.set_detector_provider(
        model_manager.get_current_detector
    )
    video_analysis_api.set_preprocessor(inference_engine.preprocessor)
    video_analysis_api.set_rule_engine(rule_engine)
    video_analysis_api.set_sop_manager(sop_manager)

    # Wire up labeling API
    from backend.api.labeling import set_detector
    set_detector(detector)
    from backend.api import labeling as labeling_api
    labeling_api.set_detector_provider(model_manager.get_current_detector)

    # Wire up monitor API for candidate tracking
    monitor_api.set_inference_engine(inference_engine)
    monitor_api.set_rule_engine(rule_engine)
    monitor_api.set_sop_manager(sop_manager)

    # Cache SOP definitions to avoid reading YAML on every frame
    _sop_cache: dict[str, object] = {}

    def _reload_sop_cache():
        _sop_cache.clear()
        for meta in sop_manager.list_sops():
            try:
                sop = sop_manager.load(meta["sop_id"])
                _sop_cache[meta["sop_id"]] = sop
            except Exception as e:
                logger.warning(f"Failed to cache SOP {meta['sop_id']}: {e}")

    _reload_sop_cache()

    def _active_camera_ids():
        if multi_camera:
            return multi_camera.get_active_cameras()
        if camera and camera.is_running:
            return ["default"]
        return []

    def _resync_bound_instances():
        sync_sop_instances(
            state_machine,
            _sop_cache,
            _active_camera_ids(),
            bindings=binding_manager.list_bindings(),
        )

    bindings_api.set_on_change_callback(_resync_bound_instances)

    # Wire up SOP change callback: reload rules + cache when SOPs are created/deleted
    from backend.api.sop import set_on_change_callback
    def _on_sop_change():
        _load_sop_rules(sop_manager, rule_engine)
        _reload_sop_cache()
        _resync_bound_instances()
        logger.info("Reloaded SOP rules and cache after change")
    set_on_change_callback(_on_sop_change)
    training_api.set_on_sop_change_callback(_on_sop_change)

    # Detection result callback: detection → rules → state machine → alert → db → ws
    def _frame_for_camera(camera_id: str):
        engine = (
            multi_camera.get_engine(camera_id)
            if multi_camera
            else inference_engine
        )
        if engine is None:
            return None
        frame, _ = engine.get_latest_result()
        return frame

    def on_detection(camera_id, result):
        """Process each detection through the full pipeline."""
        # Hand gesture recognition
        gesture_results = []
        hand_features = np.zeros(
            TOTAL_HAND_FEATURE_SIZE,
            dtype=np.float32,
        )
        temporal_prediction = TemporalPrediction(False, None, 0.0, -1, [])
        try:
            frame = _frame_for_camera(camera_id)
            if frame is not None:
                hand_features, gesture_results = gesture_runtime.process(
                    frame,
                    camera_id,
                )
        except Exception as e:
            logger.debug(f"Gesture classification error: {e}")

        fused_features = fuse_features(result, hand_features)
        # Record frame + fused features if training session is active
        if training_session.is_recording:
            training_session.record_frame(result, features=fused_features)
        temporal_prediction = temporal_runtime.update(
            camera_id,
            fused_features,
        )
        monitor_api.update_temporal_prediction(camera_id, {
            "camera_id": camera_id,
            "ready": temporal_prediction.ready,
            "action": temporal_prediction.action,
            "confidence": temporal_prediction.confidence,
            "class_index": temporal_prediction.class_index,
        })

        # Compute candidates + run rule engine in one pass
        all_candidates = []
        sop_ids = list(_sop_cache.keys())

        for sop_id in sop_ids:
            # Rule engine evaluation (with gesture support)
            events = rule_engine.evaluate(
                sop_id,
                result,
                gesture_results,
                temporal_action=temporal_prediction.action,
                temporal_confidence=temporal_prediction.confidence,
            )

            # Candidate scoring
            sop = _sop_cache.get(sop_id)
            if sop:
                for step in sop.steps:
                    expected = set(step.rule.expected_objects)
                    matching = [
                        d for d in result.detections
                        if d.class_name in expected and d.confidence >= step.rule.min_confidence
                    ]
                    if matching:
                        avg_conf = sum(d.confidence for d in matching) / len(matching)
                        match_ratio = len(matching) / max(len(expected), 1)
                        all_candidates.append({
                            "sop_id": sop_id,
                            "step_id": step.step_id,
                            "step_name": step.name,
                            "confidence": round(avg_conf, 3),
                            "match_ratio": round(match_ratio, 3),
                            "score": round(avg_conf * match_ratio, 3),
                            "matched_objects": [d.class_name for d in matching],
                            "temporal_action": temporal_prediction.action,
                            "temporal_confidence": temporal_prediction.confidence,
                        })

            _, transitions = state_machine.process_frame_with_transitions(
                camera_id,
                sop_id,
                events,
            )
            for transition in transitions:
                if transition.new_status is StepStatus.ACTIVE:
                    continue

                source_event = transition.source_event
                if source_event is not None:
                    source_event.camera_id = camera_id
                timeout_seconds = None
                if source_event is None:
                    instance = state_machine.get_instance(
                        transition.sop_id,
                        camera_id=camera_id,
                    )
                    if instance is not None:
                        step = next(
                            (
                                item
                                for item in instance.definition.steps
                                if item.step_id == transition.step_id
                            ),
                            None,
                        )
                        timeout_seconds = step.timeout if step else None
                effective_event = _transition_event(
                    source_event,
                    transition,
                    timeout_seconds=timeout_seconds,
                )
                alert = alert_manager.process_event(effective_event)
                metrics.record_event(camera_id, effective_event.status)

                # Save screenshot for important state changes
                screenshot_path = None
                if transition.new_status is StepStatus.COMPLETED:
                    from backend.api.video import save_screenshot
                    screenshot_path = save_screenshot(
                        effective_event.sop_id,
                        effective_event.step_id,
                        "completed",
                        camera_id=camera_id,
                    )

                outbox_messages = []
                external_payload = effective_event.to_dict()
                external_payload["state_changed"] = True
                external_payload["step_status"] = effective_event.status
                outbox_messages.append(("sop_event", external_payload))
                if alert:
                    outbox_messages.append(("alert", {
                        "alert_id": alert.alert_id,
                        "level": alert.level,
                        "camera_id": alert.camera_id,
                        "sop_id": alert.sop_id,
                        "step_id": alert.step_id,
                        "step_name": alert.step_name,
                        "message": alert.message,
                        "timestamp": alert.timestamp.isoformat(),
                    }))

                _save_record(
                    effective_event,
                    screenshot_path,
                    outbox_messages=outbox_messages,
                )

                _broadcast("sop_event", effective_event.to_dict())
                if alert:
                    _broadcast("alert", _alert_payload(alert))

            instance = state_machine.get_instance(sop_id, camera_id=camera_id)
            if instance is not None and instance.is_terminal:
                _persist_sop_run(instance)

            restart_demo_sop_if_complete(
                state_machine,
                _sop_cache,
                camera_id,
                sop_id,
                demo_mode=settings.demo_mode,
                repeat_demo_sop=settings.demo_repeat_sop,
                repeat_delay_seconds=settings.demo_repeat_delay_seconds,
            )

        # Update top-3 candidates (include gesture info)
        for candidate in all_candidates:
            candidate["gestures"] = [
                {"gesture": g.gesture, "confidence": g.confidence, "hand": g.hand_index}
                for g in gesture_results
            ]
        all_candidates.sort(key=lambda c: c["score"], reverse=True)
        monitor_api.update_candidates(all_candidates[:3], camera_id=camera_id)

        # Broadcast gesture updates if any detected
        if gesture_results:
            _broadcast("gesture", {
                "camera_id": camera_id,
                "gestures": [
                    {
                        "gesture": g.gesture,
                        "confidence": g.confidence,
                        "hand": g.hand_index,
                        "finger_curl": g.finger_curl,
                    }
                    for g in gesture_results
                ]
            })

    inference_engine.set_result_callback(
        lambda result: on_detection("default", result)
    )

    # Start camera(s)
    if not settings.camera_enabled:
        logger.info(
            "Camera disabled by configuration - running in API-only mode"
        )
        active_camera_ids = []
    elif settings.camera_devices:
        # Multi-camera mode
        multi_camera = MultiCameraManager()
        video_api.set_multi_camera(multi_camera)
        multi_camera.set_callback(
            lambda cam_id, result: on_detection(cam_id, result)
        )
        results = multi_camera.start()
        for engine in multi_camera.get_engines():
            model_manager.register_engine(engine)
        for cam_id, ok in results.items():
            if ok:
                logger.info(f"Multi-camera: /dev/video{cam_id} active")
            else:
                logger.warning(f"Multi-camera: /dev/video{cam_id} failed")
        if not any(results.values()):
            logger.warning("No cameras available - running in API-only mode")
        active_camera_ids = [
            camera_id for camera_id, ok in results.items() if ok
        ]
    else:
        # Single camera mode
        camera_ok = camera.start()
        if camera_ok:
            inference_engine.start()
            model_manager.register_engine(inference_engine)
            active_camera_ids = ["default"]
        else:
            logger.warning("Camera not available - running in API-only mode")
            active_camera_ids = []

    restore_result = state_machine.restore(
        sop_state_store.load(),
        _sop_cache,
        allowed_cameras=set(active_camera_ids),
    )
    if restore_result["restored"]:
        logger.info(
            "Restored %s in-flight SOP instance(s); skipped %s",
            restore_result["restored"],
            restore_result["skipped"],
        )
    sync_sop_instances(
        state_machine,
        _sop_cache,
        active_camera_ids,
        bindings=binding_manager.list_bindings(),
    )
    sop_state_store.save(state_machine)
    gesture_runtime.retain_cameras(set(active_camera_ids))

    # Start heartbeat + timeout supervision background tasks
    global _heartbeat_task, _timeout_task
    _heartbeat_task = asyncio.create_task(heartbeat_loop())
    start_broadcast_worker(settings.websocket_broadcast_queue_size)
    _timeout_task = asyncio.create_task(
        timeout_loop(settings.timeout_check_interval)
    )
    _retention_task = asyncio.create_task(
        retention_loop(settings.retention_check_interval_seconds)
    )

    yield

    # Shutdown
    logger.info("Shutting down AI SOP Monitor...")
    if state_machine is not None:
        sop_state_store.save(state_machine)
    tasks = [
        t
        for t in (_heartbeat_task, _timeout_task, _retention_task)
        if t is not None
    ]
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    await stop_broadcast_worker()
    _heartbeat_task = None
    _timeout_task = None
    _retention_task = None
    if outbox_worker is not None:
        outbox_worker.stop(timeout=settings.event_shutdown_flush_seconds)
    if multi_camera:
        if not multi_camera.stop():
            logger.error("One or more camera capture threads did not stop")
    if inference_engine:
        inference_engine.stop()
    if camera:
        if not camera.stop():
            logger.error("Camera capture thread did not stop")
    event_dispatcher.stop(
        flush_timeout=settings.event_shutdown_flush_seconds,
    )


# Create FastAPI app
app = FastAPI(
    title=settings.app_name,
    description="AI-powered SOP compliance monitoring system",
    version=__version__,
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
if settings.security_headers_enabled:
    app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RequestLoggingMiddleware)

# Register routers
app.include_router(auth_router)
app.include_router(users_router)
app.include_router(audit_router)
app.include_router(ws_router)
app.include_router(sop_router)
app.include_router(monitor_api.router)
app.include_router(video_api.router)
app.include_router(video_analysis_router)
app.include_router(alert_config_router)
app.include_router(stats_router)
app.include_router(training_router)
app.include_router(labeling_router)
app.include_router(yolo_training_router)
app.include_router(bindings_router)
app.include_router(integrations_router)
app.include_router(maintenance_router)
app.include_router(observability_router)


# Static frontend directory, populated by `npm run build`.
_static_dir = Path(__file__).parent.parent / "static"


def _resolve_spa_file(full_path: str, static_dir: Path) -> Path:
    """Resolve an SPA path while keeping it inside the static directory."""
    base = static_dir.resolve()
    candidate = (base / full_path).resolve()
    if not candidate.is_relative_to(base):
        raise HTTPException(status_code=404)
    return candidate


@app.get("/")
async def root():
    """Root endpoint serves the SPA when built, else API info."""
    if _static_dir.is_dir():
        from fastapi.responses import FileResponse
        return FileResponse(str(_static_dir / "index.html"))
    return {
        "name": settings.app_name,
        "version": __version__,
        "status": "running",
    }


@app.get("/health")
async def health():
    snapshot = metrics.snapshot()
    camera_count = (
        len(multi_camera.get_active_cameras())
        if multi_camera
        else int(bool(camera and camera.is_running))
    )
    inference_running = (
        any(engine.is_running for engine in multi_camera._engines.values())
        if multi_camera
        else bool(inference_engine and inference_engine.is_running)
    )
    uptime = max(snapshot["uptime_seconds"], 0.001)
    inference_count = snapshot["totals"]["inference_count"]
    detectors = (
        multi_camera.get_detectors()
        if multi_camera
        else (
            [inference_engine.detector]
            if inference_engine and inference_engine.is_running
            else []
        )
    )
    inference_health = build_inference_health(
        detectors,
        settings,
        camera_enabled=settings.camera_enabled,
        inference_running=inference_running,
    )
    dispatcher_status = event_dispatcher.status()
    outbox_status = outbox_worker.status() if outbox_worker else {}
    mqtt_required = "mqtt" in (dispatcher_status.get("sink_names") or [])
    db = SessionLocal()
    try:
        bridge_last_seen = db.query(
            func.max(BridgeConsumer.last_seen_epoch)
        ).scalar()
        ack_counts = {
            status: count
            for status, count in (
                db.query(IntegrationAck.status, func.count(IntegrationAck.id))
                .group_by(IntegrationAck.status)
                .all()
            )
        }
    finally:
        db.close()
    integration_health = build_integration_health(
        dispatcher_status,
        outbox_status,
        bridge_required=mqtt_required,
        bridge_last_seen_epoch=bridge_last_seen,
        now=time.time(),
        heartbeat_timeout=30.0,
        ack_counts=ack_counts,
    )
    return {
        "version": __version__,
        "status": inference_health["status"],
        "camera": camera_count > 0,
        "camera_count": camera_count,
        "inference": inference_running,
        "inference_health": inference_health,
        "inference_fps": round(inference_count / uptime, 3),
        "metrics": snapshot,
        "integrations": integration_health,
        "outbox": outbox_status,
        "dead_letters": (
            dead_letter_store.stats()
            if dead_letter_store is not None
            else {"count": 0}
        ),
        "storage": disk_usage_report(),
    }


# NOTE: the SPA catch-all must be registered LAST — FastAPI matches routes in
# registration order, so registering it earlier would shadow `/` and `/health`.
if _static_dir.is_dir():
    # Serve assets with proper MIME types and caching
    app.mount("/assets", StaticFiles(directory=str(_static_dir / "assets")), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str):
        """Catch-all: serve frontend files or fall back to index.html for SPA routing."""
        # Don't intercept API/WS/docs/health/screenshots routes
        if full_path.startswith(("api/", "video/", "ws/", "docs", "openapi", "health", "screenshots/")):
            raise HTTPException(status_code=404)
        file_path = _resolve_spa_file(full_path, _static_dir)
        if file_path.is_file():
            from fastapi.responses import FileResponse
            return FileResponse(str(file_path))
        from fastapi.responses import FileResponse
        return FileResponse(str(_static_dir / "index.html"))
