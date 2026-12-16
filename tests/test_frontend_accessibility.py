"""Password-manager accessibility contracts for authentication forms."""

from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def test_login_inputs_declare_password_manager_autocomplete():
    text = (
        ROOT / "frontend" / "src" / "views" / "Login.vue"
    ).read_text(encoding="utf-8")

    assert 'autocomplete="username"' in text
    assert 'autocomplete="current-password"' in text


def test_change_password_form_identifies_username():
    text = (
        ROOT / "frontend" / "src" / "views" / "ChangePassword.vue"
    ).read_text(encoding="utf-8")

    assert 'name="username"' in text
    assert 'autocomplete="username"' in text
