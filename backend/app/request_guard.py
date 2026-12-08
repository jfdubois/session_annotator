from http.cookies import SimpleCookie

from app.import_service import MAX_UPLOAD
from app.security import COOKIE, valid_session_token

MAX_REQUEST_BYTES = MAX_UPLOAD * 2 + 5 * 1024 * 1024


class RequestTooLarge(Exception):
    pass


class ImportRequestGuard:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("method") != "POST" or scope.get("path") != "/api/sessions/import":
            await self.app(scope, receive, send)
            return

        headers = {key.lower(): value for key, value in scope.get("headers", [])}
        cookie = SimpleCookie()
        try:
            cookie.load(headers.get(b"cookie", b"").decode("latin-1"))
            token = cookie.get(COOKIE).value if cookie.get(COOKIE) else None
        except Exception:
            token = None
        if not valid_session_token(token):
            await self._respond(send, 401, b'{"detail":"Sign in to import a session."}')
            return

        content_length = headers.get(b"content-length")
        if content_length:
            try:
                if int(content_length) > MAX_REQUEST_BYTES:
                    await self._respond(send, 413, b'{"detail":"Import request exceeds the total upload limit."}')
                    return
            except ValueError:
                await self._respond(send, 400, b'{"detail":"Invalid Content-Length header."}')
                return

        received = 0
        too_large = False
        responses = []

        async def limited_receive():
            nonlocal received, too_large
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > MAX_REQUEST_BYTES:
                    too_large = True
                    raise RequestTooLarge()
            return message

        async def buffered_send(message):
            responses.append(message)

        try:
            await self.app(scope, limited_receive, buffered_send)
        except RequestTooLarge:
            too_large = True
        if too_large:
            await self._respond(send, 413, b'{"detail":"Import request exceeds the total upload limit."}')
            return
        for message in responses:
            await send(message)

    @staticmethod
    async def _respond(send, status: int, body: bytes):
        await send({"type": "http.response.start", "status": status, "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})
