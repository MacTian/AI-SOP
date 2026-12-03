"""Integration acknowledgement contract (PLC/bridge → backend)."""

from uuid import uuid4

from backend.config import settings


def _payload(event_id=None, status="acked"):
    return {
        "event_id": event_id or uuid4().hex,
        "sink": "opcua",
        "status": status,
        "detail": {"tag": "ns=2;s=AI_SOP.STATUS"},
    }


def test_ack_requires_authentication(client):
    response = client.post("/api/integrations/acks", json=_payload())

    assert response.status_code == 401


def test_create_and_list_ack(client, auth_headers):
    payload = _payload()

    response = client.post(
        "/api/integrations/acks", json=payload, headers=auth_headers
    )
    assert response.status_code == 200
    body = response.json()
    assert body["event_id"] == payload["event_id"]
    assert body["sink"] == "opcua"
    assert body["status"] == "acked"
    assert body["acked_at"] is not None

    listed = client.get(
        "/api/integrations/acks",
        params={"event_id": payload["event_id"]},
        headers=auth_headers,
    )
    assert listed.status_code == 200
    acks = listed.json()["acks"]
    assert len(acks) == 1
    assert acks[0]["event_id"] == payload["event_id"]


def test_duplicate_ack_is_idempotent(client, auth_headers):
    payload = _payload()

    first = client.post(
        "/api/integrations/acks", json=payload, headers=auth_headers
    )
    second = client.post(
        "/api/integrations/acks", json=payload, headers=auth_headers
    )

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["id"] == second.json()["id"]

    listed = client.get(
        "/api/integrations/acks",
        params={"event_id": payload["event_id"]},
        headers=auth_headers,
    )
    assert len(listed.json()["acks"]) == 1


def test_timeout_ack_has_no_acked_timestamp(client, auth_headers):
    payload = _payload(status="timeout")

    response = client.post(
        "/api/integrations/acks", json=payload, headers=auth_headers
    )

    assert response.status_code == 200
    assert response.json()["status"] == "timeout"
    assert response.json()["acked_at"] is None


def test_ack_accepts_device_token(client, monkeypatch):
    monkeypatch.setattr(settings, "integration_ack_token", "device-secret")

    response = client.post(
        "/api/integrations/acks",
        json=_payload(),
        headers={"X-AI-SOP-Ack-Token": "device-secret"},
    )
    assert response.status_code == 200

    rejected = client.post(
        "/api/integrations/acks",
        json=_payload(),
        headers={"X-AI-SOP-Ack-Token": "wrong"},
    )
    assert rejected.status_code == 401


def test_ack_rejects_unknown_status(client, auth_headers):
    response = client.post(
        "/api/integrations/acks",
        json=_payload(status="bogus"),
        headers=auth_headers,
    )

    assert response.status_code == 422
