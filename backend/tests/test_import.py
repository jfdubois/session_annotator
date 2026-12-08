import hashlib
import io
import json

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app import import_service
from app.database import SessionRecord, create_db_and_tables, get_session
from app.main import app


def transcript(segments=None):
    return {
        "text": "synthetic fixture",
        "format": "segmented",
        "segments": segments or [
            {"text": "Bonjour.", "start": 0.25, "end": 1.0, "timestamp": "00:00:00", "speaker": "speaker_0"}
        ],
    }


def segment(start=0.25, end=1.0, **extra):
    return {"text": "Synthetic dialogue.", "start": start, "end": end, **extra}


@pytest.fixture
def client(tmp_path, monkeypatch):
    from sqlmodel import Session, create_engine

    engine = create_engine(f"sqlite:///{tmp_path / 'test.sqlite'}", connect_args={"check_same_thread": False})
    create_db_and_tables(engine)
    app.state.test_engine = engine

    def override_session():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    monkeypatch.setattr(import_service, "probe_audio_duration", lambda _path: 2.0)
    monkeypatch.setenv("APP_PASSWORD", "test-password")
    monkeypatch.setenv("APP_SECRET", "test-signing-secret-long-enough-for-tests")
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "files"))
    with TestClient(app) as test_client:
        test_client.post("/api/auth/login", json={"password": "test-password"})
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()


def upload(client, data=None, audio=b"fLaCsynthetic-audio", name="Example session"):
    raw = json.dumps(data or transcript(), ensure_ascii=False).encode()
    return client.post(
        "/api/sessions/import",
        data={"name": name},
        files={
            "transcript": ("../../transcript.json", io.BytesIO(raw), "application/json"),
            "audio": ("../../recording.flac", io.BytesIO(audio), "audio/flac"),
        },
    ), raw, audio


def test_import_preserves_transcript_and_audio_bytes_at_generated_paths(client):
    original = transcript()
    response, raw_json, raw_audio = upload(client, original)
    assert response.status_code == 201
    created = response.json()
    assert created["name"] == "Example session"
    assert created["source_sha256"] == hashlib.sha256(raw_audio).hexdigest()

    readback = client.get(f"/api/sessions/{created['id']}")
    assert readback.status_code == 200
    assert readback.json()["transcript"] == original
    with Session(app.state.test_engine) as db:
        record = db.get(SessionRecord, created["id"])
        assert record is not None
        assert "recording.flac" not in record.audio_path
        assert "transcript.json" not in record.transcript_path
        assert json.loads(open(record.transcript_path, "rb").read()) == json.loads(raw_json)
        assert open(record.audio_path, "rb").read() == raw_audio


@pytest.mark.parametrize("data", [
    {"format": "words", "segments": [segment()]},
    {"format": "segmented", "segments": [segment(float("nan"), 1)]},
    {"format": "segmented", "segments": [segment(-1, 1)]},
    {"format": "segmented", "segments": [segment(1, 0.5)]},
    {"format": "segmented", "segments": [segment(1.2, 1.5), segment(0.2, 0.5)]},
    {"format": "segmented", "segments": [segment(0.2, 1), segment(0.8, 1.2)]},
    {"format": "segmented", "segments": [segment(0.2, 2.1)]},
])
def test_import_rejects_invalid_segment_contract_without_creating_session(client, data):
    response, _, _ = upload(client, data)
    assert response.status_code == 422
    with Session(app.state.test_engine) as db:
        assert db.exec(select(SessionRecord)).all() == []
    assert client.get("/api/sessions/not-created").status_code == 404


def test_import_accepts_missing_source_speaker(client):
    response, _, _ = upload(client, {"format": "segmented", "segments": [segment()]})
    assert response.status_code == 201


@pytest.mark.parametrize("name", ["", "   ", "x" * 201])
def test_import_rejects_invalid_session_name(client, name):
    response, _, _ = upload(client, name=name)
    assert response.status_code == 422


def test_import_requires_both_files(client):
    response = client.post("/api/sessions/import", data={"name": "Session"}, files={
        "transcript": ("session.json", json.dumps(transcript()), "application/json")
    })
    assert response.status_code == 422


def test_import_rejects_malformed_json(client):
    response = client.post("/api/sessions/import", data={"name": "Broken"}, files={
        "transcript": ("source.json", b"{not json", "application/json"),
        "audio": ("source.flac", b"fLaCsynthetic", "audio/flac"),
    })
    assert response.status_code == 422
    assert "valid UTF-8 JSON" in response.json()["detail"]


def test_import_rejects_non_flac_content(client):
    response, _, _ = upload(client, audio=b"not a flac file")
    assert response.status_code == 422
    assert "FLAC" in response.json()["detail"]


def test_import_rejects_extremely_large_integer_timestamps_as_validation_error(client):
    huge = 10 ** 1000
    response, _, _ = upload(client, {"format": "segmented", "segments": [segment(huge, huge + 1)]})
    assert response.status_code == 422
