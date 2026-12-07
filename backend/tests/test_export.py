import io
import json

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, create_engine

from app import import_service
from app.database import get_session
from app.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.sqlite'}", connect_args={"check_same_thread": False})
    from app.database import create_db_and_tables

    create_db_and_tables(engine)
    app.state.test_engine = engine

    def override_session():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    monkeypatch.setattr(import_service, "probe_audio_duration", lambda _path: 10.0)
    monkeypatch.setenv("APP_PASSWORD", "test-password")
    monkeypatch.setenv("APP_SECRET", "test-signing-secret-long-enough-for-tests")
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "files"))
    with TestClient(app) as test_client:
        test_client.post("/api/auth/login", json={"password": "test-password"})
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()


def test_export_returns_segments_with_reviewed_speaker_values_only(client):
    source = {
        "text": "source-level text must not be part of the compact export",
        "format": "segmented",
        "segments": [
            {"text": "Assigned line", "start": 0.25, "end": 1.0, "timestamp": "00:00:00", "speaker": "speaker_0"},
            {"text": "Irrelevant line", "start": 1.2, "end": 2.0, "timestamp": "00:00:01", "speaker": "speaker_0"},
            {"text": "Unknown line", "start": 2.2, "end": 3.0, "timestamp": "00:00:02", "speaker": "speaker_1"},
            {"text": "Unreviewed line", "start": 3.2, "end": 4.0, "timestamp": "00:00:03", "speaker": "speaker_9"},
        ],
    }
    imported = client.post(
        "/api/sessions/import",
        data={"name": "Compact export"},
        files={
            "transcript": ("source.json", io.BytesIO(json.dumps(source).encode()), "application/json"),
            "audio": ("source.flac", io.BytesIO(b"fLaCsynthetic"), "audio/flac"),
        },
    )
    assert imported.status_code == 201
    session_id = imported.json()["id"]

    speaker = client.post("/api/settings/speakers", json={"name": "Narrator", "description": "Example narration tag"})
    assert speaker.status_code == 201
    revision = 0
    for index, status, speaker_id in (
        (0, "assigned", speaker.json()["id"]),
        (1, "irrelevant", None),
        (2, "unknown", None),
    ):
        response = client.put(
            f"/api/sessions/{session_id}/annotations/{index}",
            json={
                "status": status,
                "speaker_scope": "global" if speaker_id else None,
                "speaker_id": speaker_id,
                "label_ids": [],
                "expected_annotation_revision": revision,
            },
        )
        assert response.status_code == 200
        revision = response.json()["annotation_revision"]

    response = client.get(f"/api/sessions/{session_id}/export")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    exported = response.json()
    assert set(exported.keys()) == {"speaker_tags", "system_tags", "segments"}
    assert exported["speaker_tags"] == [{"name": "Narrator", "description": "Example narration tag", "scope": "global"}]
    assert {item["name"] for item in exported["system_tags"]} == {"Irrelevant", "Unknown"}
    assert all(item["description"] for item in exported["system_tags"])
    assert len(exported["segments"]) == 4
    assert exported["segments"][0] == {**source["segments"][0], "speaker": "Narrator"}
    assert exported["segments"][1] == {**source["segments"][1], "speaker": "Irrelevant"}
    assert exported["segments"][2] == {**source["segments"][2], "speaker": "Unknown"}
    assert exported["segments"][3] == {key: value for key, value in source["segments"][3].items() if key != "speaker"}
    assert client.get(f"/api/sessions/{session_id}").json()["transcript"] == source
