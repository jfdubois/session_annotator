from datetime import datetime, timezone

import pytest
from pydantic import ValidationError
from sqlalchemy import text
from sqlmodel import Session

from app.catalog_service import get_playback_preference, list_settings
from app.config import settings
from app.database import create_db_and_tables, engine_for_path
from app.main import PlaybackPreferenceInput


def test_runtime_settings_expose_configurable_speech_service_without_model_setting(monkeypatch):
    monkeypatch.setenv("APP_PASSWORD", "safe-test-password-123")
    monkeypatch.setenv("APP_SECRET", "safe-test-secret-12345678901234567890")
    monkeypatch.setenv("SPEECH_SERVICE_URL", "http://speech.internal:8000/")
    monkeypatch.setenv("SPEECH_MODEL", "ignored-model")

    config = settings()

    assert config.speech_service_url == "http://speech.internal:8000"
    assert not hasattr(config, "speech_model")


def test_new_preferences_default_to_english_and_text_only(tmp_path):
    engine = engine_for_path(str(tmp_path / "settings.sqlite3"))
    create_db_and_tables(engine)

    with Session(engine) as db:
        preference = get_playback_preference(db)

    assert preference == {
        "advance_on_assignment": False,
        "speech_provider": "none",
        "ui_language": "en",
        "speech_language": "en",
    }


def test_migration_preserves_existing_playback_and_speech_settings(tmp_path):
    engine = engine_for_path(str(tmp_path / "legacy.sqlite3"))
    with engine.begin() as connection:
        connection.execute(text(
            "CREATE TABLE playbackpreference ("
            "id INTEGER PRIMARY KEY, advance_on_assignment BOOLEAN NOT NULL, "
            "speech_provider VARCHAR(20) NOT NULL, updated_at DATETIME NOT NULL)"
        ))
        connection.execute(text(
            "INSERT INTO playbackpreference (id, advance_on_assignment, speech_provider, updated_at) "
            "VALUES (1, 1, 'browser', :updated_at)"
        ), {"updated_at": datetime.now(timezone.utc).isoformat()})

    create_db_and_tables(engine)

    with Session(engine) as db:
        preference = get_playback_preference(db)

    assert preference == {
        "advance_on_assignment": True,
        "speech_provider": "browser",
        "ui_language": "en",
        "speech_language": "en",
    }


def test_supported_speech_languages_include_english_french_and_multilingual_options():
    engine = engine_for_path(":memory:")
    create_db_and_tables(engine)
    with Session(engine) as db:
        languages = list_settings(db).get("speech_languages", [])
    codes = set(languages)

    assert {"en", "fr", "es", "zh"}.issubset(codes)
    assert len(codes) >= 90


def test_invalid_speech_language_is_rejected_by_settings_input():
    with pytest.raises(ValidationError, match="speech_language"):
        PlaybackPreferenceInput.model_validate({
            "advance_on_assignment": False,
            "speech_provider": "none",
            "ui_language": "en",
            "speech_language": "not-a-language",
        })


def test_invalid_ui_language_is_rejected_by_settings_input():
    with pytest.raises(ValidationError, match="ui_language"):
        PlaybackPreferenceInput.model_validate({
            "advance_on_assignment": False,
            "speech_provider": "none",
            "ui_language": "fr-CA",
            "speech_language": "en",
        })
