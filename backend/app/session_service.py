import shutil
import uuid
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import delete
from sqlmodel import Session

from app.database import (
    AnnotationLabelLink,
    AnnotationUndo,
    SegmentAnnotation,
    SegmentCorrection,
    SessionProgress,
    SessionRecord,
    SessionSpeaker,
)


def delete_session(db: Session, session_id: str, data_dir: Path) -> None:
    record = db.get(SessionRecord, session_id)
    if record is None:
        raise HTTPException(404, "Session not found.")

    sessions_root = (data_dir / "sessions").resolve()
    project_dir = (sessions_root / session_id).resolve()
    if project_dir.parent != sessions_root or project_dir.name != session_id:
        raise HTTPException(500, "Stored project path is invalid.")
    expected_transcript = project_dir / "source.json"
    expected_audio = project_dir / "source.flac"
    if Path(record.transcript_path).resolve() != expected_transcript or Path(record.audio_path).resolve() != expected_audio:
        raise HTTPException(500, "Stored project files are outside the project directory.")
    if project_dir.exists() and not project_dir.is_dir():
        raise HTTPException(500, "Stored project directory is invalid.")

    tombstone = sessions_root / f".deleting-{uuid.uuid4().hex}"
    moved_files = False
    if project_dir.exists():
        project_dir.rename(tombstone)
        moved_files = True

    try:
        db.exec(delete(AnnotationLabelLink).where(AnnotationLabelLink.session_id == session_id))
        db.exec(delete(SegmentAnnotation).where(SegmentAnnotation.session_id == session_id))
        db.exec(delete(SegmentCorrection).where(SegmentCorrection.session_id == session_id))
        db.exec(delete(SessionProgress).where(SessionProgress.session_id == session_id))
        db.exec(delete(AnnotationUndo).where(AnnotationUndo.session_id == session_id))
        db.exec(delete(SessionSpeaker).where(SessionSpeaker.session_id == session_id))
        db.delete(record)
        db.commit()
    except Exception:
        db.rollback()
        if moved_files and tombstone.exists():
            tombstone.rename(project_dir)
        raise

    if moved_files:
        shutil.rmtree(tombstone)
