import pytest

from app.config import settings


def test_placeholder_environment_secrets_cannot_start_the_app(monkeypatch):
    monkeypatch.setenv("APP_PASSWORD", "replace-with-a-unique-password-at-least-12-characters")
    monkeypatch.setenv("APP_SECRET", "replace-with-random-secret-at-least-32-characters-long")
    with pytest.raises(RuntimeError, match="APP_PASSWORD"):
        settings()
