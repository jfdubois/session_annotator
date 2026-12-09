import asyncio
from typing import Any, Callable

import httpx

from app.config import settings

MULTILINGUAL_MODEL = "Systran/faster-whisper-small"


class SpeechRecognitionError(Exception):
    pass


class SpeechService:
    def __init__(
        self,
        settings_provider: Callable = settings,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self._settings_provider = settings_provider
        self._transport = transport
        self._state = "unavailable"
        self._reason: str | None = "model_not_installed"
        self._task: asyncio.Task | None = None
        self._prepare_lock = asyncio.Lock()

    def _url(self) -> str:
        return self._settings_provider().speech_service_url.rstrip("/")

    def _status(self) -> dict[str, str]:
        value = {"state": self._state}
        if self._reason:
            value["reason"] = self._reason
        return value

    async def _installed_models(self) -> set[str]:
        timeout = httpx.Timeout(10, connect=5)
        async with httpx.AsyncClient(timeout=timeout, transport=self._transport) as client:
            response = await client.get(f"{self._url()}/v1/models")
            response.raise_for_status()
            payload = response.json()
        models = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(models, list):
            raise ValueError("Speech model inventory is invalid.")
        return {item["id"] for item in models if isinstance(item, dict) and isinstance(item.get("id"), str)}

    async def get_model_status(self) -> dict[str, str]:
        if self._task is not None and not self._task.done():
            return self._status()
        try:
            if MULTILINGUAL_MODEL in await self._installed_models():
                self._state = "ready"
                self._reason = None
                return self._status()
        except (httpx.HTTPError, ValueError):
            self._state = "unavailable"
            self._reason = "service_unavailable"
            return self._status()
        if self._reason not in {"download_failed", "service_unavailable"}:
            self._state = "unavailable"
            self._reason = "model_not_installed"
        return self._status()

    async def prepare_model(self) -> dict[str, str]:
        async with self._prepare_lock:
            if self._task is not None and not self._task.done():
                return self._status()
            self._state = "checking"
            self._reason = None
            self._task = asyncio.create_task(self._prepare_model())
            return self._status()

    async def _prepare_model(self) -> None:
        try:
            if MULTILINGUAL_MODEL in await self._installed_models():
                self._state = "ready"
                self._reason = None
                return
            self._state = "preparing"
            timeout = httpx.Timeout(1800, connect=5)
            async with httpx.AsyncClient(timeout=timeout, transport=self._transport) as client:
                response = await client.post(f"{self._url()}/v1/models/{MULTILINGUAL_MODEL}")
                response.raise_for_status()
            if MULTILINGUAL_MODEL not in await self._installed_models():
                raise ValueError("Downloaded model is missing from the speech service inventory.")
            self._state = "ready"
            self._reason = None
        except httpx.HTTPError:
            self._state = "unavailable"
            self._reason = "download_failed"
        except ValueError:
            self._state = "unavailable"
            self._reason = "download_failed"

    async def transcribe_audio(self, audio: bytes, filename: str, media_type: str, language: str) -> str:
        config = self._settings_provider()
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(120, connect=5),
                transport=self._transport,
            ) as client:
                response = await client.post(
                    f"{config.speech_service_url.rstrip('/')}/v1/audio/transcriptions",
                    files={"file": (filename, audio, media_type)},
                    data={
                        "model": MULTILINGUAL_MODEL,
                        "language": language,
                        "response_format": "json",
                    },
                )
                response.raise_for_status()
                payload: Any = response.json()
                text = payload.get("text") if isinstance(payload, dict) else None
                if not isinstance(text, str):
                    raise SpeechRecognitionError("invalid_response")
                return text.strip()
        except SpeechRecognitionError:
            raise
        except (httpx.HTTPError, ValueError) as exc:
            raise SpeechRecognitionError("transcription_failed") from exc


_service = SpeechService()


async def get_model_status() -> dict[str, str]:
    return await _service.get_model_status()


async def prepare_model() -> dict[str, str]:
    return await _service.prepare_model()


async def transcribe_audio(audio: bytes, filename: str, media_type: str, language: str) -> str:
    return await _service.transcribe_audio(audio, filename, media_type, language)
