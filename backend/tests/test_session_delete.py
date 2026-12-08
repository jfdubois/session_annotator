import io
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, create_engine, select

from app.database import (
    AnnotationLabelLink,
    AnnotationUndo,
    LabelDefinition,
    SegmentAnnotation,
    SessionProgress,
    SessionRecord,
    SessionSpeaker,
    SpeakerDefinition,
    create_db_and_tables,
    get_session,
)
from app.main import app


def transcript():
    return {"text": "temporary project", "format": "segmented", "segments": [
        {"text": "Temporary line.", "start": 0.25, "end": 1.0, "timestamp": "00:00:00"}
    ]}


@pytest.fixture
def client(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.sqlite'}", connect_args={"check_same_thread": False})
    create_db_and_tables(engine)

    def override_session():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    monkeypatch.setattr("app.import_service.probe_audio_duration", lambda _path: 2.0)
    monkeypatch.setenv("APP_PASSWORD", "test-password")
    monkeypatch.setenv("APP_SECRET", "test-signing-secret-long-enough-for-tests")
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "files"))
    with TestClient(app) as test_client:
        test_client.post("/api/auth/login", json={"password": "test-password"})
        yield test_client, engine, tmp_path / "files"
    app.dependency_overrides.clear()
    engine.dispose()


def create_project(client):
    response = client.post(
        "/api/sessions/import",
        data={"name": "Temporary delete check"},
        files={
            "transcript": ("source.json", io.BytesIO(json.dumps(transcript()).encode()), "application/json"),
            "audio": ("source.flac", io.BytesIO(b"fLaCsynthetic-audio"), "audio/flac"),
        },
    )
    assert response.status_code == 201
    return response.json()


def test_delete_session_removes_project_files_and_session_data_but_keeps_global_tags(client):
    test_client, engine, data_dir = client
    created = create_project(test_client)
    session_id = created["id"]
    session_dir = data_dir / "sessions" / session_id
    assert (session_dir / "source.json").is_file()
    assert (session_dir / "source.flac").is_file()

    global_label = test_client.post("/api/settings/labels", json={"name": "Persistent label", "description": "Keep me"}).json()
    global_speaker = test_client.post("/api/settings/speakers", json={"name": "Persistent speaker", "description": "Keep me"}).json()
    speaker = test_client.post(
        f"/api/sessions/{session_id}/speakers",
        json={"name": "Temporary speaker", "description": "Delete with project"},
    ).json()
    saved = test_client.put(f"/api/sessions/{session_id}/annotations/0", json={
        "status": "assigned", "speaker_scope": "session", "speaker_id": speaker["id"],
        "label_ids": [global_label["id"]], "expected_annotation_revision": 0,
    })
    assert saved.status_code == 200
    progress = test_client.put(f"/api/sessions/{session_id}/progress", json={
        "position": 0.75, "pending_segment_index": None, "expected_progress_revision": 0,
    })
    assert progress.status_code == 200
    undone = test_client.post(f"/api/sessions/{session_id}/undo", json={"expected_annotation_revision": 1})
    assert undone.status_code == 200

    response = test_client.delete(f"/api/sessions/{session_id}")

    assert response.status_code == 204
    assert not session_dir.exists()
    assert list((data_dir / "sessions").glob(".deleting-*")) == []
    assert test_client.get(f"/api/sessions/{session_id}").status_code == 404
    with Session(engine) as db:
        assert db.get(SessionRecord, session_id) is None
        assert db.exec(select(SessionSpeaker).where(SessionSpeaker.session_id == session_id)).all() == []
        assert db.exec(select(SegmentAnnotation).where(SegmentAnnotation.session_id == session_id)).all() == []
        assert db.exec(select(AnnotationLabelLink).where(AnnotationLabelLink.session_id == session_id)).all() == []
        assert db.get(SessionProgress, session_id) is None
        assert db.get(AnnotationUndo, session_id) is None
        assert db.get(LabelDefinition, global_label["id"]) is not None
        assert db.get(SpeakerDefinition, global_speaker["id"]) is not None


def test_delete_requires_login(client):
    test_client, _engine, _data_dir = client
    test_client.post("/api/auth/logout")
    response = test_client.delete("/api/sessions/missing")
    assert response.status_code == 401


def test_delete_refuses_paths_outside_session_directory(client, tmp_path):
    test_client, engine, data_dir = client
    created = create_project(test_client)
    session_id = created["id"]
    project_dir = data_dir / "sessions" / session_id
    outside = tmp_path / "outside-project"
    outside.mkdir()
    outside_transcript = outside / "source.json"
    outside_audio = outside / "source.flac"
    outside_transcript.write_text("preserve", encoding="utf-8")
    outside_audio.write_bytes(b"preserve")
    with Session(engine) as db:
        record = db.get(SessionRecord, session_id)
        record.transcript_path = str(outside_transcript)
        record.audio_path = str(outside_audio)
        db.add(record)
        db.commit()

    response = test_client.delete(f"/api/sessions/{session_id}")

    assert response.status_code == 500
    assert project_dir.is_dir()
    assert outside_transcript.read_text(encoding="utf-8") == "preserve"
    assert outside_audio.read_bytes() == b"preserve"
