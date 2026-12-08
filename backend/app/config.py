import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    password: str
    secret: str
    data_dir: Path
    cookie_secure: bool
    speech_model: str
    speech_model_cache: Path


def settings() -> Settings:
    password = os.getenv("APP_PASSWORD", "")
    secret = os.getenv("APP_SECRET", "")
    forbidden = {"", "changeme", "change-me", "password", "secret"}
    if password.strip().lower() in forbidden or password.strip().lower().startswith("replace-with") or len(password) < 12:
        raise RuntimeError("Set APP_PASSWORD to a unique password of at least 12 characters.")
    if secret.strip().lower() in forbidden or secret.strip().lower().startswith("replace-with") or len(secret) < 32:
        raise RuntimeError("Set APP_SECRET to a random value of at least 32 characters.")
    return Settings(
        password=password,
        secret=secret,
        data_dir=Path(os.getenv("DATA_DIR", "./data")).resolve(),
        cookie_secure=os.getenv("PUBLIC_BASE_URL", "").startswith("https://"),
        speech_model=os.getenv("SPEECH_MODEL", "small.en"),
        speech_model_cache=Path(os.getenv("SPEECH_MODEL_CACHE", "./model-cache")).resolve(),
    )
