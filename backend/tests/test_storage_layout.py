from pathlib import Path

import yaml
from sqlmodel import SQLModel

from app.database import engine_for_path


def test_compose_keeps_media_and_database_on_separate_persistent_mounts():
    compose_path = Path(__file__).resolve().parents[2] / "docker-compose.yml"
    compose = yaml.safe_load(compose_path.read_text())

    service = compose["services"]["annotator"]
    environment = service["environment"]

    assert environment["DATA_DIR"] == "/data"
    assert environment["DATABASE_URL"] == "/database/annotator.sqlite3"
    assert "${DATA_PATH:-./data}:/data" in service["volumes"]
    assert "annotator_db:/database" in service["volumes"]
    assert compose["volumes"]["annotator_db"]["name"] == "annotator_db"

    dockerfile = compose_path.with_name("Dockerfile").read_text()
    assert "ENV DATA_DIR=/data DATABASE_URL=/database/annotator.sqlite3" in dockerfile


def test_database_can_live_outside_media_data_directory(tmp_path, monkeypatch):
    media_dir = tmp_path / "media"
    database_path = tmp_path / "local-db" / "annotator.sqlite3"
    monkeypatch.setenv("DATA_DIR", str(media_dir))
    monkeypatch.setenv("DATABASE_URL", str(database_path))

    engine = engine_for_path()
    try:
        SQLModel.metadata.create_all(engine)
    finally:
        engine.dispose()

    assert database_path.is_file()
    assert not media_dir.exists()
