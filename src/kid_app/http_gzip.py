import zlib

import anyio.to_thread
from starlette.datastructures import Headers, MutableHeaders
from starlette.middleware.gzip import GZipMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_THREAD_MINIMUM_SIZE = 128 * 1024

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


def _content_type(headers: Headers) -> str:
    return headers.get("content-type", "").split(";", 1)[0].strip().lower()


def _content_length(headers: Headers):
    raw = headers.get("content-length")
    if raw is None:
        return None
    try:
        return int(raw)
    except ValueError:
        return None


def _compress_chunk_sync(compressor, body: bytes, more_body: bool) -> bytes:
    chunk = compressor.compress(body)
    if more_body:
        return chunk + compressor.flush(zlib.Z_SYNC_FLUSH)
    return chunk + compressor.flush()


async def _compress_chunk(compressor, body: bytes, more_body: bool) -> bytes:
    if len(body) >= _THREAD_MINIMUM_SIZE:
        return await anyio.to_thread.run_sync(_compress_chunk_sync, compressor, body, more_body)
    return _compress_chunk_sync(compressor, body, more_body)


class SelectiveGZipMiddleware(GZipMiddleware):
    """只压白名单类型且体积够大的响应; 其它一律原样透传。

    自包含实现, 不碰 starlette 内部属性 (GZipResponder.content_type_is_excluded 等):
    那些属性在 starlette 1.0 → 1.10 之间语义变过, 子类化踩过一次线上 500 事故
    (2026-12-17 deploy #167: 父类已扣住 response.start, 子类再改标志位 →
    start 永远发不出去 → "No response returned." → 所有小响应 500)。
    """

    def __init__(self, app: ASGIApp, minimum_size: int = 1024, compresslevel: int = 6) -> None:
        # 不调 GZipMiddleware.__init__ —— 它在 starlette 各版本间有增补参数
        # (1.10 多了 thread_minimum_size / exclude_content_types), 自己持有即可。
        self.app = app
        self.minimum_size = minimum_size
        self.compresslevel = compresslevel

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        if "gzip" not in Headers(scope=scope).get("accept-encoding", ""):
            await self.app(scope, receive, send)
            return
        await _send_selective_gzip(
            self.app, scope, receive, send,
            minimum_size=self.minimum_size,
            compresslevel=self.compresslevel,
        )


async def _send_selective_gzip(
    app: ASGIApp,
    scope: Scope,
    receive: Receive,
    send: Send,
    *,
    minimum_size: int,
    compresslevel: int,
) -> None:
    start_message: Message = {}
    buffered: list[bytes] = []
    buffered_size = 0
    compressor = None
    passthrough = False

    async def send_wrapper(message: Message) -> None:
        nonlocal start_message, buffered, buffered_size, compressor, passthrough

        if message["type"] == "http.response.start":
            headers = Headers(raw=message["headers"])
            length = _content_length(headers)
            compressible = (
                message.get("status") != 206
                and headers.get("content-range") is None
                and headers.get("content-encoding") is None
                and _content_type(headers) in _COMPRESSIBLE_CONTENT_TYPES
                and (length is None or length >= minimum_size)
            )
            start_message = message
            if not compressible:
                # 不压缩 → 原样透传, start 立即发出
                passthrough = True
                await send(message)
            return

        if message["type"] == "http.response.pathsend":
            if not passthrough:
                passthrough = True
                if compressor is None and start_message:
                    await send(start_message)
            await send(message)
            return

        if message["type"] == "http.response.body":
            if passthrough:
                await send(message)
                return
            body = message.get("body", b"")
            more_body = message.get("more_body", False)

            if compressor is None:
                buffered.append(body)
                buffered_size += len(body)
                if buffered_size < minimum_size and more_body:
                    return
                if buffered_size < minimum_size:
                    # 整个响应都不到阈值 → 不压, 原样补发 start + 已缓冲的 body
                    await send(start_message)
                    passthrough = True
                    for chunk in buffered[:-1]:
                        await send({"type": "http.response.body", "body": chunk, "more_body": True})
                    await send({
                        "type": "http.response.body",
                        "body": buffered[-1],
                        "more_body": more_body,
                    })
                    buffered = []
                    buffered_size = 0
                    return
                # 到阈值 → 起压缩
                headers = MutableHeaders(raw=list(start_message["headers"]))
                headers.add_vary_header("Accept-Encoding")
                headers["Content-Encoding"] = "gzip"
                if "Content-Length" in headers:
                    del headers["Content-Length"]
                await send({**start_message, "headers": headers.raw})
                compressor = zlib.compressobj(compresslevel, zlib.DEFLATED, 16 + zlib.MAX_WBITS)
                pending = b"".join(buffered)
                buffered = []
                buffered_size = 0
                chunk = await _compress_chunk(compressor, pending, more_body)
                if chunk:
                    await send({"type": "http.response.body", "body": chunk, "more_body": more_body})
                return

            chunk = await _compress_chunk(compressor, body, more_body)
            if chunk:
                await send({"type": "http.response.body", "body": chunk, "more_body": more_body})
            return

        await send(message)

    await app(scope, receive, send_wrapper)
