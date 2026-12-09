import asyncio
from types import SimpleNamespace

import httpx
import pytest

from app import main, speech_service
from app.speech_service import MULTILINGUAL_MODEL, SpeechService
from app.security import require_login


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main, "settings", lambda: None)
    monkeypatch.setattr(main, "create_db_and_tables", lambda _engine: None)
    main.app.dependency_overrides[require_login] = lambda: None

    class Client:
        def request(self, method, url, **kwargs):
            async def perform():
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=main.app),
                    base_url="http://test",
                ) as test_client:
                    return await test_client.request(method, url, **kwargs)

            return asyncio.run(perform())

        def get(self, url, **kwargs):
            return self.request("GET", url, **kwargs)

        def post(self, url, **kwargs):
            return self.request("POST", url, **kwargs)

    yield Client()
    main.app.dependency_overrides.clear()


def test_speech_status_reports_model_readiness(client, monkeypatch):
    async def ready_status():
        return {"state": "ready"}

    monkeypatch.setattr(speech_service, "get_model_status", ready_status, raising=False)

    response = client.get("/api/speech/status")

    assert response.status_code == 200
    assert response.json() == {"state": "ready"}


def test_prepare_endpoint_starts_model_download(client, monkeypatch):
    async def start_preparation():
        return {"state": "preparing"}

    monkeypatch.setattr(speech_service, "prepare_model", start_preparation, raising=False)

    response = client.post("/api/speech/prepare")

    assert response.status_code == 200
    assert response.json() == {"state": "preparing"}


def test_transcription_passes_selected_language_to_speech_service(client, monkeypatch):
    captured = {}

    async def transcribe(audio, filename, media_type, language):
        captured["language"] = language
        captured["audio"] = audio
        return "Bonjour"

    monkeypatch.setattr(main, "_speech_duration", lambda _path: 1.0)
    monkeypatch.setattr(speech_service, "transcribe_audio", transcribe)

    response = client.post(
        "/api/speech/transcribe",
        files={"audio": ("correction.webm", b"non-empty recording", "audio/webm")},
        data={"language": "fr"},
    )

    assert response.status_code == 200
    assert response.json() == {"text": "Bonjour"}
    assert captured["language"] == "fr"


def test_prepare_downloads_multilingual_model_and_reaches_ready():
    installed = set()
    requests = []

    async def handler(request):
        requests.append((request.method, request.url.path))
        if request.method == "GET":
            return httpx.Response(200, json={"data": [{"id": model} for model in installed]})
        installed.add(MULTILINGUAL_MODEL)
        return httpx.Response(200, text=f"Model '{MULTILINGUAL_MODEL}' downloaded")

    service = SpeechService(
        settings_provider=lambda: SimpleNamespace(speech_service_url="http://speaches:8000"),
        transport=httpx.MockTransport(handler),
    )

    async def prepare_and_wait():
        initial = await service.prepare_model()
        assert initial["state"] == "checking"
        await service._task
        return await service.get_model_status()

    assert asyncio.run(prepare_and_wait()) == {"state": "ready"}
    assert ("POST", f"/v1/models/{MULTILINGUAL_MODEL}") in requests


def test_status_reports_speech_service_unavailable():
    async def handler(request):
        raise httpx.ConnectError("offline", request=request)

    service = SpeechService(
        settings_provider=lambda: SimpleNamespace(speech_service_url="http://speaches:8000"),
        transport=httpx.MockTransport(handler),
    )

    assert asyncio.run(service.get_model_status()) == {
        "state": "unavailable",
        "reason": "service_unavailable",
    }


def test_concurrent_prepare_requests_share_one_download():
    installed = set()
    started = asyncio.Event()
    release = asyncio.Event()
    download_count = 0

    async def handler(request):
        nonlocal download_count
        if request.method == "GET":
            return httpx.Response(200, json={"data": [{"id": model} for model in installed]})
        download_count += 1
        started.set()
        await release.wait()
        installed.add(MULTILINGUAL_MODEL)
        return httpx.Response(200, text="downloaded")

    service = SpeechService(
        settings_provider=lambda: SimpleNamespace(speech_service_url="http://speaches:8000"),
        transport=httpx.MockTransport(handler),
    )

    async def prepare_twice():
        first = await service.prepare_model()
        await started.wait()
        second = await service.prepare_model()
        release.set()
        await service._task
        return first, second

    first, second = asyncio.run(prepare_twice())
    assert first["state"] == "checking"
    assert second["state"] == "preparing"
    assert download_count == 1


def test_failed_download_reports_unavailable():
    async def handler(request):
        if request.method == "GET":
            return httpx.Response(200, json={"data": []})
        return httpx.Response(500, json={"detail": "download failed"})

    service = SpeechService(
        settings_provider=lambda: SimpleNamespace(speech_service_url="http://speaches:8000"),
        transport=httpx.MockTransport(handler),
    )

    async def prepare_and_wait():
        await service.prepare_model()
        await service._task
        return service._status()

    assert asyncio.run(prepare_and_wait()) == {
        "state": "unavailable",
        "reason": "download_failed",
    }


def test_transcription_forwards_selected_language():
    captured = {}

    async def handler(request):
        captured["body"] = request.content.decode("latin-1")
        return httpx.Response(200, json={"text": "Bonjour"})

    service = SpeechService(
        settings_provider=lambda: SimpleNamespace(speech_service_url="http://speaches:8000"),
        transport=httpx.MockTransport(handler),
    )

    text = asyncio.run(service.transcribe_audio(b"audio", "clip.webm", "audio/webm", "fr"))

    assert text == "Bonjour"
    assert 'name="language"\r\n\r\nfr\r\n' in captured["body"]
