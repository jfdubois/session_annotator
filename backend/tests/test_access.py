from fastapi.testclient import TestClient

import app.main as main_module
from app.main import app


def test_session_api_requires_valid_login(monkeypatch, tmp_path):
    monkeypatch.setenv("APP_PASSWORD", "test-password")
    monkeypatch.setenv("APP_SECRET", "test-signing-secret-long-enough-for-tests")
    static_dir = tmp_path / "dist"
    static_dir.mkdir()
    (static_dir / "index.html").write_text('<div id="app"></div>', encoding="utf-8")
    monkeypatch.setattr(main_module, "web_dist", static_dir)
    with TestClient(app) as client:
        assert client.get("/api/sessions/not-a-session").status_code in (401, 303)
        assert client.get("/api/health").status_code == 200
        player = client.get("/sessions/demo-id")
        assert player.status_code == 200
        assert '<div id="app"></div>' in player.text
        bad = client.post("/api/auth/login", json={"password": "wrong"})
        assert bad.status_code == 401
        assert client.get("/api/sessions/not-a-session").status_code in (401, 303)
        good = client.post("/api/auth/login", json={"password": "test-password"})
        assert good.status_code == 200
        assert good.cookies.get("session")
