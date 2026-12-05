"""Role-based access control and immutable audit tests."""

from pathlib import Path
from uuid import uuid4

import pytest

from backend.config import settings


@pytest.fixture(scope="module", autouse=True)
def _cleanup_rbac_sops():
    """Remove SOP files created under the repository by these tests."""
    yield
    for path in Path(settings.sop_dir).glob("rbac_*.yaml"):
        path.unlink(missing_ok=True)


from tests.helpers import (
    TEST_USER_INITIAL_PASSWORD,
    TEST_USER_PASSWORD,
    change_password,
    login,
)


def _login(client, username, password):
    return login(client, username, password)


def _create_user(
    client,
    admin_headers,
    role,
    password=TEST_USER_INITIAL_PASSWORD,
):
    username = f"user_{uuid4().hex[:8]}"
    response = client.post(
        "/api/auth/users",
        json={"username": username, "password": password, "role": role},
        headers=admin_headers,
    )
    assert response.status_code == 200, response.text
    return response.json(), username, password


def _user_headers(client, admin_headers, role):
    user, username, password = _create_user(client, admin_headers, role)
    login = _login(client, username, password)
    assert login.status_code == 200, login.text
    payload = login.json()
    token = payload["access_token"]
    if payload.get("must_change_password"):
        changed = change_password(
            client,
            token,
            password,
            TEST_USER_PASSWORD,
        )
        assert changed.status_code == 200, changed.text
        login = _login(client, username, TEST_USER_PASSWORD)
        assert login.status_code == 200, login.text
        token = login.json()["access_token"]
    return user, {"Authorization": f"Bearer {token}"}


def _sop_payload(sop_id=None):
    sop_id = sop_id or f"rbac_{uuid4().hex[:8]}"
    return {
        "sop_id": sop_id,
        "name": "RBAC test SOP",
        "version": "1.0",
        "description": "",
        "max_total_duration": 60,
        "steps": [
            {
                "step_id": "step_1",
                "name": "Step",
                "order": 0,
                "timeout": 30,
                "rule": {"expected_objects": ["person"]},
            }
        ],
    }


def test_viewer_is_read_only(client, auth_headers):
    _user, headers = _user_headers(client, auth_headers, "viewer")

    assert client.get("/api/sop/list", headers=headers).status_code == 200
    assert client.post(
        "/api/sop/", json=_sop_payload(), headers=headers
    ).status_code == 403
    assert client.get(
        "/api/auth/users", headers=headers
    ).status_code == 403
    assert client.get("/api/audit/", headers=headers).status_code == 403


def test_operator_can_write_but_not_manage_config(client, auth_headers):
    _user, headers = _user_headers(client, auth_headers, "operator")
    payload = _sop_payload()

    created = client.post("/api/sop/", json=payload, headers=headers)
    assert created.status_code == 200, created.text
    client.delete(f"/api/sop/{payload['sop_id']}", headers=headers)

    rule = {
        "sop_id": "rbac_rule",
        "step_id": "step_1",
        "level": "warning",
        "escalation_count": 1,
        "cooldown": 0,
    }
    assert client.post(
        "/api/alerts/rules", json=rule, headers=headers
    ).status_code == 403
    assert client.get(
        "/api/auth/users", headers=headers
    ).status_code == 403


def test_admin_manages_users(client, auth_headers):
    listed = client.get("/api/auth/users", headers=auth_headers)
    assert listed.status_code == 200
    assert any(user["username"] == "admin" for user in listed.json()["users"])

    user, _username, _password = _create_user(
        client, auth_headers, "viewer"
    )
    updated = client.patch(
        f"/api/auth/users/{user['id']}",
        json={"role": "operator"},
        headers=auth_headers,
    )
    assert updated.status_code == 200
    assert updated.json()["role"] == "operator"


def test_inactive_user_cannot_login(client, auth_headers):
    user, username, password = _create_user(
        client, auth_headers, "viewer"
    )

    disabled = client.patch(
        f"/api/auth/users/{user['id']}",
        json={"is_active": False},
        headers=auth_headers,
    )
    assert disabled.status_code == 200

    assert _login(client, username, password).status_code == 401


def test_last_admin_cannot_be_deactivated(client, auth_headers):
    users = client.get("/api/auth/users", headers=auth_headers).json()["users"]
    admin = next(user for user in users if user["username"] == "admin")

    response = client.patch(
        f"/api/auth/users/{admin['id']}",
        json={"is_active": False},
        headers=auth_headers,
    )

    assert response.status_code == 400


def test_audit_chain_records_and_verifies(client, auth_headers):
    payload = _sop_payload()
    created = client.post("/api/sop/", json=payload, headers=auth_headers)
    assert created.status_code == 200

    events = client.get(
        "/api/audit/",
        params={"action": "sop.create", "target": payload["sop_id"]},
        headers=auth_headers,
    )
    assert events.status_code == 200
    assert events.json()["events"], "expected an audit entry"
    event = events.json()["events"][0]
    assert event["actor"] == "admin"
    assert event["hash"]

    verification = client.get("/api/audit/verify", headers=auth_headers)
    assert verification.status_code == 200
    assert verification.json()["valid"] is True

    client.delete(f"/api/sop/{payload['sop_id']}", headers=auth_headers)


def test_viewer_cannot_write_integration_acks(client, auth_headers):
    _user, headers = _user_headers(client, auth_headers, "viewer")
    payload = {
        "event_id": uuid4().hex,
        "sink": "opcua",
        "status": "acked",
        "detail": {},
    }

    response = client.post(
        "/api/integrations/acks", json=payload, headers=headers
    )

    assert response.status_code == 403


def test_audit_chain_survives_concurrent_appends(client):
    import threading

    from backend.audit import record_audit, verify_audit_chain
    from backend.models.database import SessionLocal

    errors = []

    def worker(index):
        db = SessionLocal()
        try:
            record_audit(
                db,
                actor=f"worker-{index}",
                action="test.concurrent",
                target=str(index),
            )
            db.commit()
        except Exception as exc:  # pragma: no cover - failure path
            errors.append(exc)
        finally:
            db.close()

    threads = [
        threading.Thread(target=worker, args=(index,))
        for index in range(10)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    db = SessionLocal()
    try:
        assert verify_audit_chain(db) is True
    finally:
        db.close()


def test_audit_rows_reject_update_and_delete(client, auth_headers):
    from sqlalchemy import text

    from backend.models.database import SessionLocal

    client.post("/api/sop/", json=_sop_payload(), headers=auth_headers)

    db = SessionLocal()
    try:
        with pytest.raises(Exception):
            db.execute(text("UPDATE audit_events SET actor = 'tampered'"))
            db.commit()
        db.rollback()

        with pytest.raises(Exception):
            db.execute(text("DELETE FROM audit_events"))
            db.commit()
        db.rollback()
    finally:
        db.close()
