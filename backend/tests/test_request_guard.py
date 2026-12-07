import asyncio

from fastapi.testclient import TestClient

from app.main import app


def test_import_authentication_runs_before_multipart_parsing(monkeypatch):
    monkeypatch.setenv("APP_PASSWORD", "test-password")
    monkeypatch.setenv("APP_SECRET", "test-signing-secret-long-enough-for-tests")
    with TestClient(app) as client:
        response = client.post("/api/sessions/import", content=b"malformed multipart", headers={
            "Content-Type": "multipart/form-data; boundary=broken",
        })
    assert response.status_code == 401


def test_import_rejects_cumulative_request_over_limit_before_parsing(monkeypatch):
    from app import request_guard

    monkeypatch.setenv("APP_PASSWORD", "test-password")
    monkeypatch.setenv("APP_SECRET", "test-signing-secret-long-enough-for-tests")
    monkeypatch.setattr(request_guard, "MAX_REQUEST_BYTES", 32)
    with TestClient(app) as client:
        client.post("/api/auth/login", json={"password": "test-password"})
        response = client.post("/api/sessions/import", content=b"x" * 33, headers={
            "Content-Type": "multipart/form-data; boundary=broken",
        })
    assert response.status_code == 413


def test_import_guard_caps_streamed_body_without_content_length(monkeypatch):
    from app import request_guard
    from app.request_guard import ImportRequestGuard
    from app.security import login_token

    monkeypatch.setenv("APP_PASSWORD", "test-password")
    monkeypatch.setenv("APP_SECRET", "test-signing-secret-long-enough-for-tests")
    monkeypatch.setattr(request_guard, "MAX_REQUEST_BYTES", 10)
    chunks = iter([
        {"type": "http.request", "body": b"123456", "more_body": True},
        {"type": "http.request", "body": b"789012", "more_body": True},
    ])
    sent = []

    async def receive(): return next(chunks)
    async def send(message): sent.append(message)
    async def inner(_scope, next_receive, _send):
        while (await next_receive()).get("more_body", False): pass

    scope = {
        "type": "http", "method": "POST", "path": "/api/sessions/import",
        "headers": [(b"cookie", f"session={login_token()}".encode())],
    }
    asyncio.run(ImportRequestGuard(inner)(scope, receive, send))
    assert sent[0]["status"] == 413
