"""Authentication helpers for tests that do not use production defaults."""

from __future__ import annotations

from fastapi.testclient import TestClient


TEST_ADMIN_INITIAL_PASSWORD = "Test-Admin-Initial-42"
TEST_ADMIN_PASSWORD = "Test-Admin-Final-42"
TEST_USER_INITIAL_PASSWORD = "Test-User-Initial-42"
TEST_USER_PASSWORD = "Test-User-Final-42"


def login(client: TestClient, username: str, password: str):
    return client.post(
        "/api/auth/login",
        data={"username": username, "password": password},
    )


def change_password(
    client: TestClient,
    token: str,
    current_password: str,
    new_password: str,
):
    return client.post(
        "/api/auth/change-password",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "current_password": current_password,
            "new_password": new_password,
        },
    )


def login_admin(client: TestClient) -> str:
    current_password = TEST_ADMIN_PASSWORD
    response = login(client, "admin", TEST_ADMIN_PASSWORD)
    if response.status_code == 401:
        current_password = TEST_ADMIN_INITIAL_PASSWORD
        response = login(
            client,
            "admin",
            TEST_ADMIN_INITIAL_PASSWORD,
        )
    assert response.status_code == 200, response.text
    payload = response.json()
    token = payload["access_token"]
    if payload.get("must_change_password"):
        changed = change_password(
            client,
            token,
            current_password,
            TEST_ADMIN_PASSWORD,
        )
        assert changed.status_code == 200, changed.text
        response = login(client, "admin", TEST_ADMIN_PASSWORD)
        assert response.status_code == 200, response.text
        token = response.json()["access_token"]
    return token


def finish_initial_password_change(
    client: TestClient,
    token: str,
    *,
    username: str = "admin",
    initial_password: str = TEST_USER_INITIAL_PASSWORD,
    final_password: str = TEST_USER_PASSWORD,
) -> str:
    response = change_password(
        client,
        token,
        initial_password,
        final_password,
    )
    assert response.status_code == 200, response.text
    response = login(client, username, final_password)
    assert response.status_code == 200, response.text
    return response.json()["access_token"]
