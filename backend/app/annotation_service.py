import json
import math
from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import delete
from sqlmodel import Session, select

from app.database import (
    AnnotationLabelLink,
    AnnotationUndo,
    LabelDefinition,
    SegmentAnnotation,
    SegmentCorrection,
    SessionProgress,
    SessionRecord,
    SessionSpeaker,
    SpeakerDefinition,
)

REVIEWED_STATES = {"assigned", "irrelevant", "unknown"}
VALID_STATES = REVIEWED_STATES | {"unreviewed"}


def _session_data(db: Session, session_id: str):
    record = db.get(SessionRecord, session_id)
    if not record:
        raise HTTPException(404, "Session not found.")
    try:
        transcript = json.loads(Path(record.transcript_path).read_text(encoding="utf-8"))
        segments = transcript["segments"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(500, "Stored transcript is unavailable.") from exc
    return record, segments


def _progress_or_default(db: Session, session_id: str) -> SessionProgress:
    return db.get(SessionProgress, session_id) or SessionProgress(session_id=session_id)


def _annotation_map(db: Session, session_id: str):
    rows = db.exec(select(SegmentAnnotation).where(SegmentAnnotation.session_id == session_id)).all()
    links = db.exec(select(AnnotationLabelLink).where(AnnotationLabelLink.session_id == session_id)).all()
    labels_by_segment: dict[int, list[str]] = {}
    for link in links:
        labels_by_segment.setdefault(link.segment_index, []).append(link.label_id)
    return rows, labels_by_segment


def get_review_state(db: Session, session_id: str) -> dict:
    _record, segments = _session_data(db, session_id)
    rows, labels_by_segment = _annotation_map(db, session_id)
    corrections = db.exec(
        select(SegmentCorrection)
        .where(SegmentCorrection.session_id == session_id)
        .order_by(SegmentCorrection.segment_index)
    ).all()
    progress = _progress_or_default(db, session_id)
    annotations = [
        {
            "segment_index": row.segment_index,
            "status": row.status,
            "speaker_scope": row.speaker_scope,
            "speaker_id": row.speaker_id,
            "label_ids": sorted(labels_by_segment.get(row.segment_index, [])),
        }
        for row in sorted(rows, key=lambda item: item.segment_index)
    ]
    reviewed_count = sum(1 for row in rows if row.status in REVIEWED_STATES)
    return {
        "annotations": annotations,
        "corrections": [{"segment_index": row.segment_index, "text": row.text} for row in corrections],
        "progress": {"position": progress.position, "pending_segment_index": progress.pending_segment_index},
        "annotation_revision": progress.annotation_revision,
        "progress_revision": progress.progress_revision,
        "reviewed_count": reviewed_count,
        "total_segments": len(segments),
    }


def _require_segment(segments: list, segment_index: int):
    if not isinstance(segment_index, int) or isinstance(segment_index, bool) or not 0 <= segment_index < len(segments):
        raise HTTPException(404, "Transcript segment not found.")


def _validate_speaker(db: Session, session_id: str, scope: str | None, speaker_id: str | None):
    if scope == "global" and speaker_id:
        speaker = db.get(SpeakerDefinition, speaker_id)
        if speaker and speaker.active:
            return
    if scope == "session" and speaker_id:
        speaker = db.get(SessionSpeaker, speaker_id)
        if speaker and speaker.session_id == session_id:
            return
    raise HTTPException(422, "Select a speaker tag available for this session.")


def _validate_labels(db: Session, label_ids: object) -> list[str]:
    if not isinstance(label_ids, list) or any(not isinstance(value, str) for value in label_ids):
        raise HTTPException(422, "label_ids must be a list of label IDs.")
    if len(label_ids) != len(set(label_ids)):
        raise HTTPException(422, "A segment cannot contain the same label more than once.")
    for label_id in label_ids:
        if not db.get(LabelDefinition, label_id):
            raise HTTPException(422, "A selected segment label is unavailable.")
    return label_ids


def _get_revisions(db: Session, session_id: str) -> SessionProgress:
    progress = db.get(SessionProgress, session_id)
    if progress is None:
        return SessionProgress(session_id=session_id)
    return progress


def _annotation_conflict(db: Session, session_id: str):
    current = get_review_state(db, session_id)
    raise HTTPException(409, detail={"message": "This session was updated elsewhere.", "annotation_revision": current["annotation_revision"], "annotations": current["annotations"]})


def save_annotation(
    db: Session,
    session_id: str,
    segment_index: int,
    *,
    status: str,
    speaker_scope: str | None,
    speaker_id: str | None,
    label_ids: object,
    expected_annotation_revision: int,
) -> dict:
    _record, segments = _session_data(db, session_id)
    _require_segment(segments, segment_index)
    if status not in VALID_STATES:
        raise HTTPException(422, "Status must be assigned, irrelevant, unknown, or unreviewed.")
    if status == "assigned":
        _validate_speaker(db, session_id, speaker_scope, speaker_id)
    elif speaker_scope is not None or speaker_id is not None:
        raise HTTPException(422, "Only assigned segments can reference a speaker.")
    clean_labels = _validate_labels(db, label_ids)

    progress = _get_revisions(db, session_id)
    if expected_annotation_revision != progress.annotation_revision:
        _annotation_conflict(db, session_id)

    old = db.exec(
        select(SegmentAnnotation).where(
            SegmentAnnotation.session_id == session_id,
            SegmentAnnotation.segment_index == segment_index,
        )
    ).first()
    old_label_links = db.exec(
        select(AnnotationLabelLink).where(
            AnnotationLabelLink.session_id == session_id,
            AnnotationLabelLink.segment_index == segment_index,
        )
    ).all()
    undo = db.get(AnnotationUndo, session_id) or AnnotationUndo(session_id=session_id, segment_index=segment_index, had_annotation=False)
    undo.segment_index = segment_index
    undo.had_annotation = old is not None
    undo.previous_status = old.status if old else None
    undo.previous_speaker_scope = old.speaker_scope if old else None
    undo.previous_speaker_id = old.speaker_id if old else None
    undo.previous_label_ids = json.dumps(sorted(link.label_id for link in old_label_links))
    undo.action_revision = progress.annotation_revision + 1

    db.exec(
        delete(AnnotationLabelLink).where(
            AnnotationLabelLink.session_id == session_id,
            AnnotationLabelLink.segment_index == segment_index,
        )
    )
    if status == "unreviewed" and not clean_labels:
        if old:
            db.delete(old)
    else:
        annotation = old or SegmentAnnotation(session_id=session_id, segment_index=segment_index, status=status)
        annotation.status = status
        annotation.speaker_scope = speaker_scope if status == "assigned" else None
        annotation.speaker_id = speaker_id if status == "assigned" else None
        annotation.updated_at = datetime.now(timezone.utc)
        db.add(annotation)
        for label_id in clean_labels:
            db.add(AnnotationLabelLink(session_id=session_id, segment_index=segment_index, label_id=label_id))

    progress.annotation_revision += 1
    progress.updated_at = datetime.now(timezone.utc)
    db.add(progress)
    db.add(undo)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    return get_review_state(db, session_id)


def save_segment_correction(
    db: Session,
    session_id: str,
    segment_index: int,
    *,
    text: object,
    expected_annotation_revision: int,
) -> dict:
    _record, segments = _session_data(db, session_id)
    _require_segment(segments, segment_index)
    if not isinstance(text, str):
        raise HTTPException(422, "Correction text must be text.")
    clean_text = text.strip()
    if not clean_text or len(clean_text) > 5000:
        raise HTTPException(422, "Correction text must be between 1 and 5000 characters.")

    progress = _get_revisions(db, session_id)
    if expected_annotation_revision != progress.annotation_revision:
        _annotation_conflict(db, session_id)

    correction = db.exec(
        select(SegmentCorrection).where(
            SegmentCorrection.session_id == session_id,
            SegmentCorrection.segment_index == segment_index,
        )
    ).first()
    now = datetime.now(timezone.utc)
    if correction is None:
        correction = SegmentCorrection(session_id=session_id, segment_index=segment_index, text=clean_text, updated_at=now)
    else:
        correction.text = clean_text
        correction.updated_at = now
    progress.annotation_revision += 1
    progress.updated_at = now
    db.add(correction)
    db.add(progress)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    return get_review_state(db, session_id)


def undo_annotation(db: Session, session_id: str, expected_annotation_revision: int) -> dict:
    _record, segments = _session_data(db, session_id)
    progress = _get_revisions(db, session_id)
    if expected_annotation_revision != progress.annotation_revision:
        _annotation_conflict(db, session_id)
    undo = db.get(AnnotationUndo, session_id)
    if undo is None or undo.action_revision != progress.annotation_revision:
        raise HTTPException(409, "There is no recent annotation action to undo.")
    _require_segment(segments, undo.segment_index)
    current = db.exec(
        select(SegmentAnnotation).where(
            SegmentAnnotation.session_id == session_id,
            SegmentAnnotation.segment_index == undo.segment_index,
        )
    ).first()
    db.exec(
        delete(AnnotationLabelLink).where(
            AnnotationLabelLink.session_id == session_id,
            AnnotationLabelLink.segment_index == undo.segment_index,
        )
    )
    if undo.had_annotation:
        restored = current or SegmentAnnotation(
            session_id=session_id,
            segment_index=undo.segment_index,
            status=undo.previous_status or "unknown",
        )
        restored.status = undo.previous_status or "unknown"
        restored.speaker_scope = undo.previous_speaker_scope
        restored.speaker_id = undo.previous_speaker_id
        restored.updated_at = datetime.now(timezone.utc)
        db.add(restored)
        for label_id in json.loads(undo.previous_label_ids):
            db.add(AnnotationLabelLink(session_id=session_id, segment_index=undo.segment_index, label_id=label_id))
    elif current:
        db.delete(current)
    db.delete(undo)
    progress.annotation_revision += 1
    progress.updated_at = datetime.now(timezone.utc)
    db.add(progress)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    return get_review_state(db, session_id)


def save_progress(
    db: Session,
    session_id: str,
    *,
    position: object,
    pending_segment_index: object,
    expected_progress_revision: int,
) -> dict:
    record, segments = _session_data(db, session_id)
    if isinstance(position, bool) or not isinstance(position, (float, int)) or not math.isfinite(position):
        raise HTTPException(422, "Position must be a finite number.")
    clean_position = float(position)
    if clean_position < 0 or clean_position > record.media_duration:
        raise HTTPException(422, "Position is outside the recording duration.")
    if pending_segment_index is not None:
        _require_segment(segments, pending_segment_index)

    progress = _get_revisions(db, session_id)
    if expected_progress_revision != progress.progress_revision:
        raise HTTPException(
            409,
            detail={
                "message": "Playback position was updated elsewhere.",
                "position": progress.position,
                "pending_segment_index": progress.pending_segment_index,
                "progress_revision": progress.progress_revision,
            },
        )
    progress.position = clean_position
    progress.pending_segment_index = pending_segment_index
    progress.progress_revision += 1
    progress.updated_at = datetime.now(timezone.utc)
    db.add(progress)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {
        "position": progress.position,
        "pending_segment_index": progress.pending_segment_index,
        "progress_revision": progress.progress_revision,
    }
