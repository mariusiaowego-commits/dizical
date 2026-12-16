from starlette.datastructures import Headers
from starlette.middleware.gzip import GZipMiddleware, GZipResponder
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_COMPRESSIBLE_CONTENT_TYPES = frozenset({
    "application/javascript",
    "application/json",
    "application/manifest+json",
    "application/x-javascript",
    "application/xml",
    "image/svg+xml",
    "text/css",
    "text/html",
    "text/javascript",
    "text/plain",
    "text/xml",
})


def _should_compress(headers: Headers, minimum_size: int) -> bool:
    content_type = headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type not in _COMPRESSIBLE_CONTENT_TYPES:
        return False
    content_length = headers.get("content-length")
    if content_length is None:
        return True
    try:
        return int(content_length) >= minimum_size
    except ValueError:
        return True


class _SelectiveGZipResponder(GZipResponder):
    async def send_with_compression(self, message: Message) -> None:
        await super().send_with_compression(message)
        if message["type"] == "http.response.start":
            if not _should_compress(Headers(raw=message["headers"]), self.minimum_size):
                self.content_type_is_excluded = True


class SelectiveGZipMiddleware(GZipMiddleware):
    """Avoid compressing binary or small responses even when BaseHTTPMiddleware streams them."""

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        if "gzip" not in Headers(scope=scope).get("accept-encoding", ""):
            await super().__call__(scope, receive, send)
            return
        responder = _SelectiveGZipResponder(
            self.app,
            self.minimum_size,
            compresslevel=self.compresslevel,
        )
        await responder(scope, receive, send)
