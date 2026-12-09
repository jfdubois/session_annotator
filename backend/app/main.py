from contextlib import asynccontextmanager
from datetime import timezone
from pathlib import Path
import subprocess
from tempfile import NamedTemporaryFile

from fastapi import Depends, FastAPI, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field as PydanticField, field_validator
from sqlmodel import Session

from app import annotation_service, catalog_service, export_service, session_service, speech_service
from app.config import settings
from app.database import SessionRecord, create_db_and_tables, engine, get_session
from app.import_service import import_pair
from app.request_guard import ImportRequestGuard
from app.security import COOKIE, login_token, require_login, verify_password
from app.speech_languages import WHISPER_LANGUAGE_CODES


@asynccontextmanager
async def lifespan(_app):
    settings()
    create_db_and_tables(engine)
    yield


app = FastAPI(title="Session Annotator", lifespan=lifespan)
app.add_middleware(ImportRequestGuard)
web_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"


class DefinitionInput(BaseModel):
    name: str = PydanticField(min_length=1, max_length=80)
    description: str = PydanticField(default="", max_length=1000)


class PlaybackPreferenceInput(BaseModel):
    advance_on_assignment: bool
    speech_provider: str | None = None
    ui_language: str | None = None
    speech_language: str | None = None

    @field_validator("ui_language")
    @classmethod
    def validate_ui_language(cls, value):
        if value is not None and value not in {"en", "fr-FR"}:
            raise ValueError("ui_language must be en or fr-FR.")
        return value

    @field_validator("speech_language")
    @classmethod
    def validate_speech_language(cls, value):
        if value is not None and value not in WHISPER_LANGUAGE_CODES:
            raise ValueError("speech_language is not supported by the configured Whisper model.")
        return value


class SegmentCorrectionInput(BaseModel):
    text: str = PydanticField(min_length=1, max_length=5000)
    expected_annotation_revision: int = PydanticField(ge=0)


MAX_SPEECH_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_SPEECH_DURATION_SECONDS = 30
SPEECH_SUFFIXES = {
    "audio/webm": ".webm",
    "audio/ogg": ".ogg",
    "audio/mp4": ".mp4",
    "audio/mpeg": ".mp3",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/aac": ".aac",
}


def _speech_duration(path: Path) -> float:
    try:
        result = subprocess.run(
            [
                "ffprobe",
                "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(path),
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=10,
        )
        return float(result.stdout.strip())
    except Exception as exc:
        raise HTTPException(422, "The recording format is not supported.") from exc


class SpeakerPaletteEntry(BaseModel):
    id: str
    color: str
    active: bool


class SpeakerPaletteInput(BaseModel):
    speakers: list[SpeakerPaletteEntry]


class AnnotationInput(BaseModel):
    status: str
    speaker_scope: str | None = None
    speaker_id: str | None = None
    label_ids: list[str] = PydanticField(default_factory=list)
    expected_annotation_revision: int = PydanticField(ge=0)


class UndoInput(BaseModel):
    expected_annotation_revision: int = PydanticField(ge=0)


class ProgressInput(BaseModel):
    position: float
    pending_segment_index: int | None = None
    expected_progress_revision: int = PydanticField(ge=0)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/sessions/{session_id}")
def player_shell(session_id: str):
    if not web_dist.is_dir():
        raise HTTPException(404, "Frontend is not built.")
    return FileResponse(web_dist / "index.html", media_type="text/html")


@app.post("/api/auth/login")
def login(payload: dict, response: Response):
    password = payload.get("password") if isinstance(payload, dict) else None
    if not isinstance(password, str) or not verify_password(password):
        raise HTTPException(401, "Incorrect password.")
    cfg = settings()
    response.set_cookie(COOKIE, login_token(), httponly=True, secure=cfg.cookie_secure, samesite="strict", max_age=60 * 60 * 24 * 14, path="/")
    return {"authenticated": True}


@app.post("/api/auth/logout", dependencies=[Depends(require_login)])
def logout(response: Response):
    response.delete_cookie(COOKIE, path="/")
    return {"authenticated": False}


@app.get("/api/auth/status", dependencies=[Depends(require_login)])
def auth_status():
    return {"authenticated": True}


@app.get("/api/settings", dependencies=[Depends(require_login)])
def get_settings(db: Session = Depends(get_session)):
    return catalog_service.list_settings(db)


@app.post("/api/settings/speakers", status_code=201, dependencies=[Depends(require_login)])
def create_global_speaker(payload: DefinitionInput, db: Session = Depends(get_session)):
    return catalog_service.create_global_speaker(db, payload.name, payload.description)


@app.patch("/api/settings/speakers/{speaker_id}", dependencies=[Depends(require_login)])
def rename_global_speaker(speaker_id: str, payload: DefinitionInput, db: Session = Depends(get_session)):
    return catalog_service.update_global_speaker(db, speaker_id, payload.name, payload.description)


@app.put("/api/settings/speakers/palette", dependencies=[Depends(require_login)])
def update_speaker_palette(payload: SpeakerPaletteInput, db: Session = Depends(get_session)):
    return {"speakers": catalog_service.update_speaker_palette(db, [entry.model_dump() for entry in payload.speakers])}


@app.post("/api/settings/labels", status_code=201, dependencies=[Depends(require_login)])
def create_label(payload: DefinitionInput, db: Session = Depends(get_session)):
    return catalog_service.create_label(db, payload.name, payload.description)


@app.patch("/api/settings/labels/{label_id}", dependencies=[Depends(require_login)])
def rename_label(label_id: str, payload: DefinitionInput, db: Session = Depends(get_session)):
    return catalog_service.update_label(db, label_id, payload.name, payload.description)


@app.put("/api/settings/playback", dependencies=[Depends(require_login)])
def set_playback_preference(payload: PlaybackPreferenceInput, db: Session = Depends(get_session)):
    return catalog_service.set_playback_preference(
        db,
        payload.advance_on_assignment,
        payload.speech_provider,
        payload.ui_language,
        payload.speech_language,
    )


@app.get("/api/sessions/{session_id}/speakers", dependencies=[Depends(require_login)])
def get_session_speakers(session_id: str, db: Session = Depends(get_session)):
    return {"speakers": catalog_service.list_session_speakers(db, session_id)}


@app.post("/api/sessions/{session_id}/speakers", status_code=201, dependencies=[Depends(require_login)])
def create_session_speaker(session_id: str, payload: DefinitionInput, db: Session = Depends(get_session)):
    return catalog_service.create_session_speaker(db, session_id, payload.name, payload.description)


@app.get("/api/sessions/{session_id}/review-state", dependencies=[Depends(require_login)])
def get_review_state(session_id: str, db: Session = Depends(get_session)):
    return annotation_service.get_review_state(db, session_id)


@app.put("/api/sessions/{session_id}/corrections/{segment_index}", dependencies=[Depends(require_login)])
def save_segment_correction(
    session_id: str,
    segment_index: int,
    payload: SegmentCorrectionInput,
    db: Session = Depends(get_session),
):
    return annotation_service.save_segment_correction(
        db,
        session_id,
        segment_index,
        text=payload.text,
        expected_annotation_revision=payload.expected_annotation_revision,
    )


@app.get("/api/speech/status", dependencies=[Depends(require_login)])
async def get_speech_status():
    return await speech_service.get_model_status()


@app.post("/api/speech/prepare", dependencies=[Depends(require_login)])
async def prepare_speech_model():
    return await speech_service.prepare_model()


@app.post("/api/speech/transcribe", dependencies=[Depends(require_login)])
async def transcribe_speech(audio: UploadFile = File(...), language: str = Form(default="en")):
    if language not in WHISPER_LANGUAGE_CODES:
        await audio.close()
        raise HTTPException(422, "The selected speech language is not supported.")
    media_type = (audio.content_type or "").split(";", 1)[0].lower()
    suffix = SPEECH_SUFFIXES.get(media_type)
    if not suffix:
        await audio.close()
        raise HTTPException(415, "Use a supported audio recording format.")
    raw_audio = await audio.read(MAX_SPEECH_UPLOAD_BYTES + 1)
    await audio.close()
    if not raw_audio:
        raise HTTPException(422, "The recording is empty.")
    if len(raw_audio) > MAX_SPEECH_UPLOAD_BYTES:
        raise HTTPException(413, "The recording must be 10 MiB or smaller.")

    try:
        with NamedTemporaryFile(suffix=suffix) as temporary:
            temporary.write(raw_audio)
            temporary.flush()
            duration = _speech_duration(Path(temporary.name))
        if duration <= 0 or duration > MAX_SPEECH_DURATION_SECONDS:
            raise HTTPException(413, "The recording must be 30 seconds or shorter.")
        try:
            text = await speech_service.transcribe_audio(raw_audio, f"correction{suffix}", media_type, language)
        except speech_service.SpeechRecognitionError as exc:
            raise HTTPException(503, str(exc)) from exc
    finally:
        raw_audio = b""
    if not text:
        raise HTTPException(422, "No speech was recognized. Try recording again.")
    return {"text": text}


@app.put("/api/sessions/{session_id}/annotations/{segment_index}", dependencies=[Depends(require_login)])
def save_annotation(session_id: str, segment_index: int, payload: AnnotationInput, db: Session = Depends(get_session)):
    return annotation_service.save_annotation(
        db,
        session_id,
        segment_index,
        status=payload.status,
        speaker_scope=payload.speaker_scope,
        speaker_id=payload.speaker_id,
        label_ids=payload.label_ids,
        expected_annotation_revision=payload.expected_annotation_revision,
    )


@app.post("/api/sessions/{session_id}/undo", dependencies=[Depends(require_login)])
def undo_annotation(session_id: str, payload: UndoInput, db: Session = Depends(get_session)):
    return annotation_service.undo_annotation(db, session_id, payload.expected_annotation_revision)


@app.put("/api/sessions/{session_id}/progress", dependencies=[Depends(require_login)])
def save_progress(session_id: str, payload: ProgressInput, db: Session = Depends(get_session)):
    return annotation_service.save_progress(
        db,
        session_id,
        position=payload.position,
        pending_segment_index=payload.pending_segment_index,
        expected_progress_revision=payload.expected_progress_revision,
    )


@app.post("/api/sessions/import", status_code=201, dependencies=[Depends(require_login)])
async def create_session(
    name: str = Form(...), transcript: UploadFile = File(...), audio: UploadFile = File(...),
    db: Session = Depends(get_session),
):
    result = await import_pair(name, transcript, audio, settings().data_dir)
    record = SessionRecord(id=result["id"], name=result["name"], transcript_path=result["transcript_path"],
                           audio_path=result["audio_path"], source_sha256=result["source_sha256"], media_duration=result["media_duration"])
    try:
        db.add(record)
        db.commit()
    except Exception:
        db.rollback()
        import shutil
        shutil.rmtree(Path(record.audio_path).parent, ignore_errors=True)
        raise
    return {"id": record.id, "name": record.name, "source_sha256": record.source_sha256,
            "media_duration": record.media_duration, "created_at": record.created_at}


@app.get("/api/sessions", dependencies=[Depends(require_login)])
def list_sessions(db: Session = Depends(get_session)):
    return {"sessions": export_service.list_sessions(db)}


@app.delete("/api/sessions/{session_id}", status_code=204, dependencies=[Depends(require_login)])
def delete_session(session_id: str, db: Session = Depends(get_session)):
    session_service.delete_session(db, session_id, settings().data_dir)
    return Response(status_code=204)


@app.get("/api/sessions/{session_id}/export", dependencies=[Depends(require_login)])
def export_session(session_id: str, db: Session = Depends(get_session)):
    import json
    from fastapi.responses import Response

    payload, name = export_service.build_annotated_export(session_id, db)
    filename = export_service.safe_export_filename(name)
    return Response(
        content=json.dumps(payload, ensure_ascii=False, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/sessions/{session_id}/export-text", dependencies=[Depends(require_login)])
def export_session_text(session_id: str, db: Session = Depends(get_session)):
    content, name = export_service.build_readable_export(session_id, db)
    filename = export_service.safe_text_export_filename(name)
    return Response(
        content=content,
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/sessions/{session_id}", dependencies=[Depends(require_login)])
def get_session_record(session_id: str, db: Session = Depends(get_session)):
    record = db.get(SessionRecord, session_id)
    if not record:
        raise HTTPException(404, "Session not found.")
    import json
    try:
        transcript = json.loads(Path(record.transcript_path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise HTTPException(500, "Stored transcript is unavailable.") from exc
    return {"id": record.id, "name": record.name, "transcript": transcript,
            "media_duration": record.media_duration, "created_at": record.created_at}


@app.get("/api/sessions/{session_id}/audio", dependencies=[Depends(require_login)])
def get_audio(session_id: str, db: Session = Depends(get_session)):
    record = db.get(SessionRecord, session_id)
    if not record or not Path(record.audio_path).is_file():
        raise HTTPException(404, "Session audio not found.")
    return FileResponse(record.audio_path, media_type="audio/flac", filename="session.flac", content_disposition_type="inline")


if web_dist.is_dir():
    from fastapi.staticfiles import StaticFiles
    app.mount("/", StaticFiles(directory=web_dist, html=True), name="frontend")
