from pathlib import Path


def test_container_copies_only_backend_application_sources():
    project = Path(__file__).resolve().parents[2]
    dockerfile = (project / "Dockerfile").read_text(encoding="utf-8")
    dockerignore = (project / ".dockerignore").read_text(encoding="utf-8")
    assert "COPY backend ./backend" not in dockerfile
    assert "COPY backend/pyproject.toml" in dockerfile
    assert "COPY backend/app ./backend/app" in dockerfile
    assert "**/data" in dockerignore
