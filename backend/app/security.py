import hmac

from fastapi import Cookie, HTTPException, Request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.config import settings

COOKIE = "session"


def _serializer():
    return URLSafeTimedSerializer(settings().secret, salt="annotator-session-v1")


def verify_password(candidate: str) -> bool:
    return hmac.compare_digest(candidate.encode(), settings().password.encode())


def require_login(request: Request, session: str | None = Cookie(default=None)):
    if not session:
        raise HTTPException(status_code=401, detail="Sign in to access this session.")
    try:
        user = _serializer().loads(session, max_age=60 * 60 * 24 * 14)
    except (BadSignature, SignatureExpired):
        raise HTTPException(status_code=401, detail="Your sign-in expired. Sign in again.")
    if user != "owner":
        raise HTTPException(status_code=401, detail="Sign in to access this session.")
    return user


def login_token() -> str:
    return _serializer().dumps("owner")


def valid_session_token(token: str | None) -> bool:
    if not token:
        return False
    try:
        return _serializer().loads(token, max_age=60 * 60 * 24 * 14) == "owner"
    except (BadSignature, SignatureExpired):
        return False
