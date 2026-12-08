import hashlib
import json
import math
import os
import subprocess
import tempfile
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile

MAX_UPLOAD = 512 * 1024 * 1024
CHUNK = 1024 * 1024


def validate_transcript(data: object, duration: float) -> dict:
    if not isinstance(data, dict) or data.get("format") != "segmented" or not isinstance(data.get("segments"), list):
        raise HTTPException(422, "Transcript must have format 'segmented' and a segments array.")
    segments = data["segments"]
    if not segments:
        raise HTTPException(422, "Transcript segments must not be empty.")
    prior_end = 0.0
    for index, segment in enumerate(segments):
        field = f"segments[{index}]"
        if not isinstance(segment, dict) or not isinstance(segment.get("text"), str) or not segment["text"].strip():
            raise HTTPException(422, f"{field}.text must be non-empty text.")
        if "speaker" in segment and not isinstance(segment["speaker"], str):
            raise HTTPException(422, f"{field}.speaker must be a string when present.")
        start, end = segment.get("start"), segment.get("end")
        if not _finite_number(start) or start < 0:
            raise HTTPException(422, f"{field}.start must be a finite non-negative number.")
        if not _finite_number(end) or end <= start:
            raise HTTPException(422, f"{field}.end must be finite and greater than start.")
        if index and start < prior_end:
            raise HTTPException(422, f"{field}.start overlaps or precedes the previous segment.")
        if end > duration:
            raise HTTPException(422, f"{field}.end exceeds the audio duration.")
        prior_end = end
    return data


def _finite_number(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    if isinstance(value, int):
        return True
    return math.isfinite(value)


def probe_audio_duration(path: str | Path) -> float:
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
            check=True, capture_output=True, text=True, timeout=30,
        )
        duration = float(result.stdout.strip())
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        raise HTTPException(422, "Audio must be a readable FLAC file.") from exc
    if not math.isfinite(duration) or duration <= 0:
        raise HTTPException(422, "Audio duration could not be determined.")
    return duration


async def copy_limited(upload: UploadFile, destination: Path) -> str:
    digest = hashlib.sha256()
    size = 0
    with destination.open("xb") as output:
        while chunk := await upload.read(CHUNK):
            size += len(chunk)
            if size > MAX_UPLOAD:
                raise HTTPException(413, "Each uploaded file must be 512 MB or smaller.")
            digest.update(chunk)
            output.write(chunk)
    if size == 0:
        raise HTTPException(422, "Uploaded files must not be empty.")
    return digest.hexdigest()


async def import_pair(name: str, transcript_upload: UploadFile, audio_upload: UploadFile, data_dir: Path):
    clean_name = name.strip()
    if not clean_name or len(clean_name) > 200:
        raise HTTPException(422, "Session name must be between 1 and 200 characters.")
    if Path(transcript_upload.filename or "").suffix.lower() != ".json":
        raise HTTPException(422, "Transcript file must use the .json extension.")
    if Path(audio_upload.filename or "").suffix.lower() != ".flac":
        raise HTTPException(422, "Audio file must use the .flac extension.")
    root = data_dir / "sessions"
    root.mkdir(parents=True, exist_ok=True)
    session_id = str(uuid.uuid4())
    final_dir = root / session_id
    temp_dir = Path(tempfile.mkdtemp(prefix="import-", dir=root))
    json_tmp, audio_tmp = temp_dir / "source.json", temp_dir / "source.flac"
    try:
        await copy_limited(transcript_upload, json_tmp)
        audio_hash = await copy_limited(audio_upload, audio_tmp)
        with audio_tmp.open("rb") as audio_file:
            signature = audio_file.read(4)
        if signature != b"fLaC":
            raise HTTPException(422, "Audio content is not a FLAC file.")
        try:
            data = json.loads(json_tmp.read_text(encoding="utf-8"), parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            raise HTTPException(422, "Transcript file must contain valid UTF-8 JSON.") from exc
        duration = probe_audio_duration(audio_tmp)
        validate_transcript(data, duration)
        final_dir.mkdir()
        json_path, audio_path = final_dir / "source.json", final_dir / "source.flac"
        os.replace(json_tmp, json_path)
        os.replace(audio_tmp, audio_path)
        return {"id": session_id, "name": clean_name, "transcript_path": str(json_path), "audio_path": str(audio_path),
                "source_sha256": audio_hash, "media_duration": duration, "transcript": data}
    except Exception:
        if final_dir.exists():
            import shutil
            shutil.rmtree(final_dir, ignore_errors=True)
        raise
    finally:
        import shutil
        shutil.rmtree(temp_dir, ignore_errors=True)
