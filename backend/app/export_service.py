import json
import re
from pathlib import Path

from fastapi import HTTPException
from sqlmodel import Session, select

from app.database import (
    SegmentAnnotation,
    SegmentCorrection,
    SessionProgress,
    SessionRecord,
    SessionSpeaker,
    SpeakerDefinition,
)


def _read_source(record: SessionRecord) -> dict:
    try:
        source = json.loads(Path(record.transcript_path).read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise HTTPException(500, 'Stored transcript is unavailable.') from exc
    if not isinstance(source, dict):
        raise HTTPException(500, 'Stored transcript has an unsupported root format.')
    return source


def build_annotated_export(session_id: str, db: Session) -> tuple[dict, str]:
    record = db.get(SessionRecord, session_id)
    if record is None:
        raise HTTPException(404, 'Session not found.')
    source = _read_source(record)
    rows = db.exec(select(SegmentAnnotation).where(SegmentAnnotation.session_id == session_id).order_by(SegmentAnnotation.segment_index)).all()
    global_speakers = db.exec(select(SpeakerDefinition).order_by(SpeakerDefinition.name_key)).all()
    session_speakers = db.exec(
        select(SessionSpeaker)
        .where(SessionSpeaker.session_id == session_id)
        .order_by(SessionSpeaker.name_key)
    ).all()
    speakers = {item.id: item.name for item in [*global_speakers, *session_speakers]}
    annotations_by_index = {row.segment_index: row for row in rows}
    correction_rows = db.exec(
        select(SegmentCorrection).where(SegmentCorrection.session_id == session_id)
    ).all()
    corrections_by_index = {row.segment_index: row.text for row in correction_rows}
    export_segments = []
    for index, original_segment in enumerate(source.get('segments', [])):
        segment = dict(original_segment)
        if index in corrections_by_index:
            segment['text'] = corrections_by_index[index]
        annotation = annotations_by_index.get(index)
        if annotation is None or annotation.status == 'unreviewed':
            segment.pop('speaker', None)
        elif annotation.status == 'assigned':
            speaker_name = speakers.get(annotation.speaker_id)
            if speaker_name is None:
                raise HTTPException(500, 'An assigned speaker tag is unavailable.')
            segment['speaker'] = speaker_name
        elif annotation.status in {'irrelevant', 'unknown'}:
            segment['speaker'] = 'Irrelevant' if annotation.status == 'irrelevant' else 'Unknown'
        else:
            raise HTTPException(500, 'A saved annotation has an unsupported status.')
        export_segments.append(segment)
    return {
        'speaker_tags': [
            {'name': item.name, 'description': item.description, 'scope': 'global'}
            for item in global_speakers
        ] + [
            {'name': item.name, 'description': item.description, 'scope': 'session'}
            for item in session_speakers
        ],
        'system_tags': [
            {'name': 'Irrelevant', 'description': 'The transcript line does not need a speaker tag.'},
            {'name': 'Unknown', 'description': 'The speaker cannot be identified from the recording.'},
        ],
        'segments': export_segments,
    }, record.name


def safe_export_filename(name: str) -> str:
    stem = re.sub(r'[^A-Za-z0-9._-]+', '-', name.strip()).strip('.-_')[:100] or 'session'
    return f'{stem}-annotated.json'


def build_readable_export(session_id: str, db: Session) -> tuple[str, str]:
    payload, name = build_annotated_export(session_id, db)
    lines = []
    for segment in payload['segments']:
        seconds = max(0, int(float(segment.get('start', 0))))
        timestamp = f'{seconds // 3600:02d}:{(seconds % 3600) // 60:02d}:{seconds % 60:02d}'
        speaker = segment.get('speaker', 'Unreviewed')
        text = segment.get('text', '')
        lines.append(f'[{timestamp}] {speaker}: {text}')
    return '\n'.join(lines) + ('\n' if lines else ''), name


def safe_text_export_filename(name: str) -> str:
    return safe_export_filename(name).removesuffix('.json') + '.txt'


def list_sessions(db: Session) -> list[dict]:
    records = db.exec(select(SessionRecord).order_by(SessionRecord.created_at.desc())).all()
    result = []
    for record in records:
        try:
            source = _read_source(record)
            total_segments = len(source.get('segments', []))
        except HTTPException:
            total_segments = 0
        annotations = db.exec(select(SegmentAnnotation).where(SegmentAnnotation.session_id == record.id)).all()
        progress = db.get(SessionProgress, record.id)
        result.append({
            'id': record.id,
            'name': record.name,
            'created_at': record.created_at,
            'media_duration': record.media_duration,
            'total_segments': total_segments,
            'reviewed_count': sum(row.status in {'assigned', 'irrelevant', 'unknown'} for row in annotations),
            'position': progress.position if progress else 0.0,
            'pending_segment_index': progress.pending_segment_index if progress else None,
        })
    return result
