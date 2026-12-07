from fastapi.testclient import TestClient
from sqlmodel import Session, create_engine

from app.database import SessionRecord, create_db_and_tables, get_session
from app.main import app


def test_audio_route_returns_authenticated_byte_ranges(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_PASSWORD", "test-password")
    monkeypatch.setenv("APP_SECRET", "test-signing-secret-long-enough-for-tests")
    engine = create_engine(f"sqlite:///{tmp_path / 'media.sqlite'}", connect_args={"check_same_thread": False})
    create_db_and_tables(engine)
    audio = tmp_path / "generated" / "source.flac"
    audio.parent.mkdir()
    audio.write_bytes(bytes(range(256)) * 4)
    with Session(engine) as db:
        db.add(SessionRecord(id="fixture-id", name="Fixture", transcript_path="", audio_path=str(audio), source_sha256="x", media_duration=2))
        db.commit()

    def override_session():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_session] = override_session
    try:
        with TestClient(app) as client:
            assert client.get("/api/sessions/fixture-id/audio", headers={"Range": "bytes=0-127"}).status_code == 401
            client.post("/api/auth/login", json={"password": "test-password"})
            response = client.get("/api/sessions/fixture-id/audio", headers={"Range": "bytes=0-127"})
            assert response.status_code == 206
            assert len(response.content) == 128
            assert response.content == bytes(range(128))
            assert response.headers["accept-ranges"] == "bytes"
            assert response.headers["content-range"] == "bytes 0-127/1024"
            assert client.get("/api/sessions/fixture-id/audio", headers={"Range": "bytes=2000-2100"}).status_code == 416
            full = client.get("/api/sessions/fixture-id/audio")
            assert full.status_code == 200 and len(full.content) == 1024
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
