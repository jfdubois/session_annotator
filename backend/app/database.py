import os
from datetime import datetime, timezone
from pathlib import Path
from sqlalchemy import UniqueConstraint

from sqlmodel import Field, Session, SQLModel, create_engine
import uuid


class SessionRecord(SQLModel, table=True):
    id: str = Field(primary_key=True)
    name: str
    transcript_path: str
    audio_path: str
    source_sha256: str
    media_duration: float
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class SpeakerDefinition(SQLModel, table=True):
    """Reusable speaker tag managed by the owner in Settings."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    name: str = Field(max_length=80)
    name_key: str = Field(unique=True, max_length=80)
    description: str = Field(default="", max_length=1000)
    sort_order: int = 0
    color: str = Field(default="lime", max_length=16)
    active: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class SessionSpeaker(SQLModel, table=True):
    """Speaker tag that belongs to a single imported recording."""

    __table_args__ = (UniqueConstraint("session_id", "name_key", name="uq_session_speaker_name"),)

    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    session_id: str = Field(index=True, foreign_key="sessionrecord.id")
    name: str = Field(max_length=80)
    name_key: str = Field(max_length=80)
    description: str = Field(default="", max_length=1000)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class LabelDefinition(SQLModel, table=True):
    """Optional, user-defined segment label with an explanatory definition."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    name: str = Field(max_length=80)
    name_key: str = Field(unique=True, max_length=80)
    description: str = Field(default="", max_length=1000)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class PlaybackPreference(SQLModel, table=True):
    """Single-owner playback preferences; row id is always 1."""

    id: int = Field(default=1, primary_key=True)
    advance_on_assignment: bool = False
    speech_provider: str = Field(default="none", max_length=20)
    ui_language: str = Field(default="en", max_length=8)
    speech_language: str = Field(default="en", max_length=8)
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class SegmentAnnotation(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("session_id", "segment_index", name="uq_session_segment_annotation"),)

    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    session_id: str = Field(index=True, foreign_key="sessionrecord.id")
    segment_index: int
    status: str = Field(max_length=20)
    speaker_scope: str | None = Field(default=None, max_length=20)
    speaker_id: str | None = Field(default=None, max_length=36)
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class SegmentCorrection(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("session_id", "segment_index", name="uq_session_segment_correction"),)

    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    session_id: str = Field(index=True, foreign_key="sessionrecord.id")
    segment_index: int
    text: str = Field(max_length=5000)
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class AnnotationLabelLink(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("session_id", "segment_index", "label_id", name="uq_annotation_label_link"),)

    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    session_id: str = Field(index=True, foreign_key="sessionrecord.id")
    segment_index: int
    label_id: str = Field(index=True, foreign_key="labeldefinition.id")


class SessionProgress(SQLModel, table=True):
    session_id: str = Field(primary_key=True, foreign_key="sessionrecord.id")
    position: float = 0.0
    pending_segment_index: int | None = None
    annotation_revision: int = 0
    progress_revision: int = 0
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class AnnotationUndo(SQLModel, table=True):
    session_id: str = Field(primary_key=True, foreign_key="sessionrecord.id")
    segment_index: int
    had_annotation: bool
    previous_status: str | None = Field(default=None, max_length=20)
    previous_speaker_scope: str | None = Field(default=None, max_length=20)
    previous_speaker_id: str | None = Field(default=None, max_length=36)
    previous_label_ids: str = "[]"
    action_revision: int = 0


def engine_for_path(path: str | None = None):
    db_path = Path(path or os.getenv("DATABASE_URL", "./data/annotator.sqlite3"))
    if "://" not in str(db_path):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        url = f"sqlite:///{db_path}"
    else:
        url = str(db_path)
    return create_engine(url, connect_args={"check_same_thread": False})


engine = engine_for_path()


def create_db_and_tables(target_engine=engine):
    SQLModel.metadata.create_all(target_engine)
    # create_all does not add columns to an existing SQLite deployment.
    # Keep this additive and deterministic so existing annotation foreign keys remain intact.
    from sqlalchemy import text

    with target_engine.begin() as connection:
        existing = {row[1] for row in connection.execute(text("PRAGMA table_info(speakerdefinition)"))}
        if "sort_order" not in existing:
            connection.execute(text("ALTER TABLE speakerdefinition ADD COLUMN sort_order INTEGER NOT NULL DEFAULT 0"))
            ids = connection.execute(text("SELECT id FROM speakerdefinition ORDER BY created_at, id")).scalars().all()
            for sort_order, speaker_id in enumerate(ids):
                connection.execute(
                    text("UPDATE speakerdefinition SET sort_order = :sort_order WHERE id = :speaker_id"),
                    {"sort_order": sort_order, "speaker_id": speaker_id},
                )
        if "color" not in existing:
            connection.execute(text("ALTER TABLE speakerdefinition ADD COLUMN color VARCHAR(16) NOT NULL DEFAULT 'lime'"))
        if "active" not in existing:
            connection.execute(text("ALTER TABLE speakerdefinition ADD COLUMN active BOOLEAN NOT NULL DEFAULT 1"))
        playback_columns = {row[1] for row in connection.execute(text("PRAGMA table_info(playbackpreference)"))}
        if "speech_provider" not in playback_columns:
            connection.execute(text("ALTER TABLE playbackpreference ADD COLUMN speech_provider VARCHAR(20) NOT NULL DEFAULT 'none'"))
        if "ui_language" not in playback_columns:
            connection.execute(text("ALTER TABLE playbackpreference ADD COLUMN ui_language VARCHAR(8) NOT NULL DEFAULT 'en'"))
        if "speech_language" not in playback_columns:
            connection.execute(text("ALTER TABLE playbackpreference ADD COLUMN speech_language VARCHAR(8) NOT NULL DEFAULT 'en'"))


def get_session():
    with Session(engine) as session:
        yield session
