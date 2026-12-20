"""Durable alert rules, history, and acknowledgements."""

from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.alert.manager import AlertManager, AlertRule
from backend.alert.store import AlertStore
from backend.extractor.event import SopEvent
from backend.models.database import Base


def _runtime(tmp_path):
    import backend.models.alert  # noqa: F401 - register tables with Base

    engine = create_engine(
        f"sqlite:///{tmp_path / 'alerts.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine)
    return AlertStore(session_factory)


def _event(step_id: str, status: str = "timeout") -> SopEvent:
    return SopEvent(
        sop_id="assembly",
        step_id=step_id,
        step_name=f"Step {step_id}",
        status=status,
        camera_id="camera-0",
    )


def test_rules_history_and_acknowledgements_survive_manager_restart(tmp_path):
    store = _runtime(tmp_path)
    first = AlertManager(store=store)
    first.add_rule(
        AlertRule(
            sop_id="assembly",
            step_id="s1",
            level="error",
            escalation_count=5,
            cooldown=12,
        )
    )
    alert_one = first.process_event(_event("s1"))
    assert alert_one is not None
    assert alert_one.alert_id == "alert-1"
    assert first.acknowledge(alert_one.alert_id) is True

    alert_two = first.process_event(_event("s2"))
    assert alert_two is not None
    assert alert_two.alert_id == "alert-2"

    # A new manager/store over the same database simulates a process restart.
    restarted = AlertManager(store=AlertStore(store.session_factory))
    rules = restarted.get_rules()
    assert rules == [
        {
            "sop_id": "assembly",
            "step_id": "s1",
            "level": "error",
            "escalation_count": 5,
            "cooldown": 12,
        }
    ]
    recent = restarted.get_recent_alerts(limit=10)
    assert [item["alert_id"] for item in recent] == ["alert-1", "alert-2"]
    assert recent[0]["acknowledged"] is True
    assert recent[1]["acknowledged"] is False
    assert recent[0]["timestamp"].endswith("+00:00")
    assert recent[1]["timestamp"].endswith("+00:00")

    alert_three = restarted.process_event(_event("s3"))
    assert alert_three is not None
    assert alert_three.alert_id == "alert-3"
    assert len(restarted.get_recent_alerts(limit=10)) == 3


def test_remove_rule_and_acknowledge_all_are_durable(tmp_path):
    store = _runtime(tmp_path)
    manager = AlertManager(store=store)
    manager.add_rule(AlertRule(sop_id="assembly", step_id="s1"))
    manager.add_rule(AlertRule(sop_id="assembly", step_id="s2"))
    manager.process_event(_event("s1"))
    manager.process_event(_event("s2"))
    manager.remove_rule("assembly", "s1")
    assert manager.acknowledge_all() == 2

    restarted = AlertManager(store=AlertStore(store.session_factory))
    assert [rule["step_id"] for rule in restarted.get_rules()] == ["s2"]
    assert all(
        item["acknowledged"]
        for item in restarted.get_recent_alerts(limit=10)
    )


def test_managers_allocate_db_backed_alert_ids_without_collision(tmp_path):
    store = _runtime(tmp_path)
    first = AlertManager(store=AlertStore(store.session_factory))
    second = AlertManager(store=AlertStore(store.session_factory))

    alert_a = first.process_event(_event("s1"))
    alert_b = second.process_event(_event("s2"))

    assert alert_a.alert_id == "alert-1"
    assert alert_b.alert_id == "alert-2"
    fresh = AlertManager(store=AlertStore(store.session_factory))
    assert [item["alert_id"] for item in fresh.get_recent_alerts(limit=10)] == [
        "alert-1",
        "alert-2",
    ]


def test_cooldown_and_escalation_state_survive_restart(tmp_path):
    store = _runtime(tmp_path)
    first = AlertManager(cooldown=300, store=AlertStore(store.session_factory))
    first.add_rule(AlertRule(
        sop_id="assembly",
        step_id="s1",
        level="warning",
        escalation_count=3,
        cooldown=300,
    ))

    initial = first.process_event(_event("s1"))
    assert initial is not None
    assert initial.level == "warning"
    assert first.process_event(_event("s1")) is None

    restarted = AlertManager(
        cooldown=300,
        store=AlertStore(store.session_factory),
    )
    escalated = restarted.process_event(_event("s1"))
    assert escalated is not None
    assert escalated.alert_id == "alert-2"
    assert escalated.level == "error"
    assert restarted.process_event(_event("s1")) is None


def test_application_alert_api_uses_persistent_store(
    client,
    auth_headers,
):
    from backend.alert.manager import AlertRule
    from backend.main import alert_manager
    from backend.models.database import SessionLocal

    created = client.post(
        "/api/alerts/rules",
        json={
            "sop_id": "persist_api",
            "step_id": "step_1",
            "level": "critical",
            "escalation_count": 2,
            "cooldown": 7,
        },
        headers=auth_headers,
    )
    assert created.status_code == 200, created.text
    listed = client.get("/api/alerts/rules", headers=auth_headers)
    assert listed.status_code == 200
    assert any(
        rule["sop_id"] == "persist_api"
        for rule in listed.json()["rules"]
    )

    alert = alert_manager.process_event(
        SopEvent(
            sop_id="persist_api",
            step_id="step_1",
            step_name="Step 1",
            status="timeout",
            camera_id="camera-1",
        )
    )
    assert alert is not None
    fresh = AlertManager(store=AlertStore(SessionLocal))
    assert fresh.get_rules() == [
        {
            "sop_id": "persist_api",
            "step_id": "step_1",
            "level": "critical",
            "escalation_count": 2,
            "cooldown": 7,
        }
    ]
    assert any(
        item["alert_id"] == alert.alert_id and item["level"] == "critical"
        for item in fresh.get_recent_alerts(limit=20)
    )

    ack = client.post(
        f"/api/monitor/alerts/{alert.alert_id}/acknowledge",
        headers=auth_headers,
    )
    assert ack.status_code == 200, ack.text
    assert any(
        item["alert_id"] == alert.alert_id and item["acknowledged"]
        for item in AlertManager(store=AlertStore(SessionLocal)).get_recent_alerts(
            limit=20
        )
    )
    client.delete(
        "/api/alerts/rules/persist_api/step_1",
        headers=auth_headers,
    )
