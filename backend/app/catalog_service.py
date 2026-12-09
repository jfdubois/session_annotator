from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.database import (
    LabelDefinition,
    PlaybackPreference,
    SessionRecord,
    SessionSpeaker,
    SpeakerDefinition,
)
from app.speech_languages import WHISPER_LANGUAGE_CODES

UI_LANGUAGES = {"en", "fr-FR"}


def _definition_values(name: object, description: object) -> tuple[str, str]:
    if not isinstance(name, str):
        raise HTTPException(422, "Name must be text.")
    clean_name = name.strip()
    if not clean_name or len(clean_name) > 80:
        raise HTTPException(422, "Name must be between 1 and 80 characters.")
    if not isinstance(description, str) or len(description) > 1000:
        raise HTTPException(422, "Description must be text of 1000 characters or fewer.")
    return clean_name, description.strip()


def _wire_definition(item):
    result = {
        "id": item.id,
        "name": item.name,
        "description": item.description,
        "created_at": item.created_at,
        "updated_at": item.updated_at,
    }
    if isinstance(item, SpeakerDefinition):
        result.update(sort_order=item.sort_order, color=item.color, active=item.active)
    return result


def _require_unique_name(db: Session, model, name: str, *, session_id: str | None = None, exclude_id: str | None = None):
    rows = db.exec(select(model)).all()
    normalized = name.casefold()
    for row in rows:
        if row.id == exclude_id or row.name.casefold() != normalized:
            continue
        if session_id is not None and getattr(row, "session_id", None) != session_id:
            continue
        raise HTTPException(409, "A tag with this name already exists in this scope.")


def _commit(db: Session):
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "A tag with this name already exists in this scope.") from exc
    except Exception:
        db.rollback()
        raise


def list_settings(db: Session) -> dict:
    speakers = db.exec(select(SpeakerDefinition).order_by(SpeakerDefinition.sort_order, SpeakerDefinition.created_at, SpeakerDefinition.id)).all()
    labels = db.exec(select(LabelDefinition).order_by(LabelDefinition.created_at, LabelDefinition.id)).all()
    preference = db.get(PlaybackPreference, 1)
    return {
        "speakers": [_wire_definition(item) for item in speakers],
        "labels": [_wire_definition(item) for item in labels],
        "speech_languages": list(WHISPER_LANGUAGE_CODES),
        "playback": {
            "advance_on_assignment": preference.advance_on_assignment if preference else False,
            "speech_provider": preference.speech_provider if preference else "none",
            "ui_language": preference.ui_language if preference else "en",
            "speech_language": preference.speech_language if preference else "en",
        },
    }


def create_global_speaker(db: Session, name: object, description: object) -> dict:
    clean_name, clean_description = _definition_values(name, description)
    _require_unique_name(db, SpeakerDefinition, clean_name)
    now = datetime.now(timezone.utc)
    last_order = db.exec(select(SpeakerDefinition.sort_order).order_by(SpeakerDefinition.sort_order.desc())).first()
    item = SpeakerDefinition(name=clean_name, name_key=clean_name.casefold(), description=clean_description, sort_order=(last_order if last_order is not None else -1) + 1, created_at=now, updated_at=now)
    db.add(item)
    _commit(db)
    return _wire_definition(item)


PALETTE_COLORS = {"lime", "violet", "blue", "amber"}


def update_speaker_palette(db: Session, entries: object) -> list[dict]:
    if not isinstance(entries, list):
        raise HTTPException(422, "Palette must be a list.")
    speakers = db.exec(select(SpeakerDefinition)).all()
    by_id = {item.id: item for item in speakers}
    ids = [entry.get("id") for entry in entries if isinstance(entry, dict)]
    if len(ids) != len(entries) or len(ids) != len(set(ids)) or set(ids) != set(by_id):
        raise HTTPException(422, "Palette must include each reusable speaker tag exactly once.")
    for position, entry in enumerate(entries):
        color = entry.get("color")
        active = entry.get("active")
        if color not in PALETTE_COLORS or not isinstance(active, bool):
            raise HTTPException(422, "Choose a supported palette color and active state.")
        item = by_id[entry["id"]]
        item.sort_order = position
        item.color = color
        item.active = active
        item.updated_at = datetime.now(timezone.utc)
        db.add(item)
    _commit(db)
    return [_wire_definition(item) for item in sorted(speakers, key=lambda row: (row.sort_order, row.created_at, row.id))]


def update_global_speaker(db: Session, speaker_id: str, name: object, description: object) -> dict:
    item = db.get(SpeakerDefinition, speaker_id)
    if not item:
        raise HTTPException(404, "Speaker tag not found.")
    clean_name, clean_description = _definition_values(name, description)
    _require_unique_name(db, SpeakerDefinition, clean_name, exclude_id=speaker_id)
    item.name = clean_name
    item.name_key = clean_name.casefold()
    item.description = clean_description
    item.updated_at = datetime.now(timezone.utc)
    db.add(item)
    _commit(db)
    return _wire_definition(item)


def create_label(db: Session, name: object, description: object) -> dict:
    clean_name, clean_description = _definition_values(name, description)
    _require_unique_name(db, LabelDefinition, clean_name)
    now = datetime.now(timezone.utc)
    item = LabelDefinition(name=clean_name, name_key=clean_name.casefold(), description=clean_description, created_at=now, updated_at=now)
    db.add(item)
    _commit(db)
    return _wire_definition(item)


def update_label(db: Session, label_id: str, name: object, description: object) -> dict:
    item = db.get(LabelDefinition, label_id)
    if not item:
        raise HTTPException(404, "Segment label not found.")
    clean_name, clean_description = _definition_values(name, description)
    _require_unique_name(db, LabelDefinition, clean_name, exclude_id=label_id)
    item.name = clean_name
    item.name_key = clean_name.casefold()
    item.description = clean_description
    item.updated_at = datetime.now(timezone.utc)
    db.add(item)
    _commit(db)
    return _wire_definition(item)


def get_playback_preference(db: Session) -> dict:
    item = db.get(PlaybackPreference, 1)
    return {
        "advance_on_assignment": item.advance_on_assignment if item else False,
        "speech_provider": item.speech_provider if item else "none",
        "ui_language": item.ui_language if item else "en",
        "speech_language": item.speech_language if item else "en",
    }


def set_playback_preference(
    db: Session,
    advance_on_assignment: object,
    speech_provider: object = None,
    ui_language: object = None,
    speech_language: object = None,
) -> dict:
    if not isinstance(advance_on_assignment, bool):
        raise HTTPException(422, "advance_on_assignment must be a boolean.")
    if speech_provider is not None and speech_provider not in {"self_hosted", "browser", "none"}:
        raise HTTPException(422, "speech_provider must be self_hosted, browser, or none.")
    if ui_language is not None and ui_language not in UI_LANGUAGES:
        raise HTTPException(422, "ui_language must be en or fr-FR.")
    if speech_language is not None and speech_language not in WHISPER_LANGUAGE_CODES:
        raise HTTPException(422, "speech_language is not supported by the configured Whisper model.")
    item = db.get(PlaybackPreference, 1)
    if item is None:
        item = PlaybackPreference(
            id=1,
            advance_on_assignment=advance_on_assignment,
            speech_provider=speech_provider or "none",
            ui_language=ui_language or "en",
            speech_language=speech_language or "en",
        )
    else:
        item.advance_on_assignment = advance_on_assignment
        if speech_provider is not None:
            item.speech_provider = speech_provider
        if ui_language is not None:
            item.ui_language = ui_language
        if speech_language is not None:
            item.speech_language = speech_language
        item.updated_at = datetime.now(timezone.utc)
    db.add(item)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {
        "advance_on_assignment": item.advance_on_assignment,
        "speech_provider": item.speech_provider,
        "ui_language": item.ui_language,
        "speech_language": item.speech_language,
    }


def list_session_speakers(db: Session, session_id: str) -> list[dict]:
    if not db.get(SessionRecord, session_id):
        raise HTTPException(404, "Session not found.")
    speakers = db.exec(
        select(SessionSpeaker)
        .where(SessionSpeaker.session_id == session_id)
        .order_by(SessionSpeaker.created_at, SessionSpeaker.id)
    ).all()
    return [{**_wire_definition(item), "session_id": item.session_id} for item in speakers]


def create_session_speaker(db: Session, session_id: str, name: object, description: object) -> dict:
    if not db.get(SessionRecord, session_id):
        raise HTTPException(404, "Session not found.")
    clean_name, clean_description = _definition_values(name, description)
    _require_unique_name(db, SessionSpeaker, clean_name, session_id=session_id)
    now = datetime.now(timezone.utc)
    item = SessionSpeaker(session_id=session_id, name=clean_name, name_key=clean_name.casefold(), description=clean_description, created_at=now, updated_at=now)
    db.add(item)
    _commit(db)
    return {**_wire_definition(item), "session_id": item.session_id}
