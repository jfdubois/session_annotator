from pathlib import Path
from threading import Lock

from faster_whisper import WhisperModel

from app.config import settings

_model: WhisperModel | None = None
_model_lock = Lock()
_transcription_lock = Lock()


class SpeechRecognitionError(Exception):
    pass


def _get_model() -> WhisperModel:
    global _model
    if _model is not None:
        return _model
    with _model_lock:
        if _model is None:
            config = settings()
            config.speech_model_cache.mkdir(parents=True, exist_ok=True)
            try:
                _model = WhisperModel(
                    config.speech_model,
                    device="cpu",
                    compute_type="int8",
                    download_root=str(config.speech_model_cache),
                )
            except Exception as exc:
                raise SpeechRecognitionError("Self-hosted speech recognition could not load its model.") from exc
    return _model


def transcribe_audio(path: Path) -> str:
    model = _get_model()
    try:
        with _transcription_lock:
            segments, _info = model.transcribe(
                str(path),
                language="en",
                beam_size=5,
                vad_filter=True,
                condition_on_previous_text=False,
            )
            text = " ".join(segment.text.strip() for segment in segments).strip()
    except Exception as exc:
        raise SpeechRecognitionError("Self-hosted speech recognition could not process this audio.") from exc
    return text
