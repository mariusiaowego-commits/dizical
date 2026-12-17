"""GZip 注册与 SSE 流式豁免契约。"""

import asyncio
import json
import zlib

import pytest
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.gzip import GZipMiddleware

from src.kid_app.app import app
from src.kid_app.http_gzip import SelectiveGZipMiddleware
from src.kid_app.maintenance import maintenance_middleware


def _run_asgi(app, path="/"):
    """直接驱动 ASGI app 捕获原始 send 消息, 避开 httpx 的自动解压/重编码。"""
    messages = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        messages.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": [(b"accept-encoding", b"gzip")],
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }
    asyncio.run(app(scope, receive, send))
    return messages


def _header_dict(message):
    return {key.lower(): value for key, value in message["headers"]}


@pytest.fixture
def client(monkeypatch):
    async def _mock_user(*args, **kwargs):
        return {"id": 1, "username": "yoyo", "role": "student"}

    monkeypatch.setattr("src.kid_app.auth.get_current_user", _mock_user)
    return TestClient(app)


def test_gzip_middleware_order_keeps_maintenance_outermost():
    classes = [m.cls for m in app.user_middleware]
    assert issubclass(SelectiveGZipMiddleware, GZipMiddleware)
    assert SelectiveGZipMiddleware in classes
    assert CORSMiddleware in classes
    assert classes.index(SelectiveGZipMiddleware) < classes.index(CORSMiddleware)
    assert classes[0] is BaseHTTPMiddleware
    assert app.user_middleware[0].kwargs.get("dispatch") is maintenance_middleware


def test_large_static_asset_is_gzipped(client):
    resp = client.get("/static/vendor/gsap.min.js", headers={"Accept-Encoding": "gzip"})
    assert resp.status_code == 200
    assert resp.headers.get("content-encoding") == "gzip"
    assert "Accept-Encoding" in resp.headers.get("vary", "")
    assert len(resp.content) > 50_000
    assert 0 < resp.num_bytes_downloaded < len(resp.content) * 0.5


def test_practice_dsh_html_is_gzipped(client):
    resp = client.get("/practice-dsh", headers={"Accept-Encoding": "gzip"})
    assert resp.status_code == 200
    assert resp.headers.get("content-encoding") == "gzip"
    assert len(resp.content) > 500_000
    assert "Accept-Encoding" in resp.headers.get("vary", "")
    assert 0 < resp.num_bytes_downloaded < len(resp.content) * 0.5


def test_binary_png_is_not_gzipped(client):
    resp = client.get(
        "/static/icons/sidebar-toggle-collapsed-256.png",
        headers={"Accept-Encoding": "gzip"},
    )
    assert resp.status_code == 200
    assert resp.headers.get("content-type", "").startswith("image/png")
    assert "content-encoding" not in resp.headers
    assert resp.headers.get("content-length") == str(len(resp.content))
    assert resp.num_bytes_downloaded == len(resp.content)


def test_small_json_is_not_gzipped(client):
    resp = client.get("/api/__maintenance__", headers={"Accept-Encoding": "gzip"})
    assert resp.status_code == 200
    assert "content-encoding" not in resp.headers
    assert len(resp.content) < 1024
    assert resp.headers.get("content-length") == str(len(resp.content))


def test_small_response_is_not_truncated_by_gzip_middleware(client):
    """回归 (2026-12-17 deploy #167 线上 500): starlette >= 1.10 会先扣住 response.start,
    等 body 到了才决定压不压缩。旧实现子类化 GZipResponder 并在父类处理完之后才改
    content_type_is_excluded → response.start 永远发不出去 → "No response returned."
    → 所有小响应 (/health/live、/health/ready、/practice-dsh 的 302) 500, 只有大页面 /login 正常。
    """
    resp = client.get("/api/__maintenance__", headers={"Accept-Encoding": "gzip"})
    assert resp.status_code == 200
    assert resp.content
    assert resp.headers.get("content-length") == str(len(resp.content))

    redirect = client.get("/config/records", headers={"Accept-Encoding": "gzip"}, follow_redirects=False)
    assert redirect.status_code == 302
    assert redirect.headers.get("content-length") == "0"


def test_sse_endpoint_is_not_gzipped(client, monkeypatch):
    def fake_stream(name):
        yield "第一段"
        yield "第二段"

    monkeypatch.setattr("src.kid_app.subject_info.generate_mood_stream", fake_stream)
    with client.stream(
        "GET",
        "/api/subject_mood/1?name=test",
        headers={"Accept-Encoding": "gzip"},
    ) as resp:
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
        assert "content-encoding" not in resp.headers
        lines = list(resp.iter_lines())

    payloads = [
        json.loads(line[6:])
        for line in lines
        if line.startswith("data: ") and line != "data: [DONE]"
    ]
    assert "".join(item["text"] for item in payloads) == "第一段第二段"
    assert any("data: [DONE]" in line for line in lines)


def test_partial_content_206_is_not_gzipped():
    payload = b"x" * 5000

    async def app(scope, receive, send):
        await send({
            "type": "http.response.start",
            "status": 206,
            "headers": [
                (b"content-type", b"text/plain; charset=utf-8"),
                (b"content-length", str(len(payload)).encode()),
                (b"content-range", b"bytes 0-4999/10000"),
            ],
        })
        await send({"type": "http.response.body", "body": payload, "more_body": False})

    messages = _run_asgi(SelectiveGZipMiddleware(app))
    assert messages[0]["status"] == 206
    assert b"content-encoding" not in _header_dict(messages[0])
    assert messages[1]["body"] == payload


def test_existing_content_encoding_is_not_recompressed():
    payload = b"already encoded " * 500

    async def app(scope, receive, send):
        await send({
            "type": "http.response.start",
            "status": 200,
            "headers": [
                (b"content-type", b"text/plain; charset=utf-8"),
                (b"content-encoding", b"br"),
            ],
        })
        await send({"type": "http.response.body", "body": payload, "more_body": False})

    messages = _run_asgi(SelectiveGZipMiddleware(app))
    assert _header_dict(messages[0])[b"content-encoding"] == b"br"
    assert messages[1]["body"] == payload


def test_pathsend_response_sends_start_first():
    async def app(scope, receive, send):
        await send({
            "type": "http.response.start",
            "status": 200,
            "headers": [(b"content-type", b"text/plain; charset=utf-8")],
        })
        await send({"type": "http.response.pathsend", "path": "/tmp/unused"})

    messages = _run_asgi(SelectiveGZipMiddleware(app))
    assert [m["type"] for m in messages] == ["http.response.start", "http.response.pathsend"]
    assert b"content-encoding" not in _header_dict(messages[0])


def test_streaming_response_flushes_each_chunk():
    first = b"a" * 2000
    second = b"b" * 500

    async def app(scope, receive, send):
        await send({
            "type": "http.response.start",
            "status": 200,
            "headers": [(b"content-type", b"application/json")],
        })
        await send({"type": "http.response.body", "body": first, "more_body": True})
        await send({"type": "http.response.body", "body": second, "more_body": False})

    messages = _run_asgi(SelectiveGZipMiddleware(app))
    assert _header_dict(messages[0])[b"content-encoding"] == b"gzip"
    bodies = [m for m in messages if m["type"] == "http.response.body"]
    assert len(bodies) == 2
    decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
    assert decoder.decompress(bodies[0]["body"]) == first
    assert decoder.decompress(bodies[1]["body"]) + decoder.flush() == second


def test_large_chunk_compresses_in_thread_and_round_trips():
    payload = b"0123456789abcdef" * 10000

    async def app(scope, receive, send):
        await send({
            "type": "http.response.start",
            "status": 200,
            "headers": [
                (b"content-type", b"text/html; charset=utf-8"),
                (b"content-length", str(len(payload)).encode()),
            ],
        })
        await send({"type": "http.response.body", "body": payload, "more_body": False})

    messages = _run_asgi(SelectiveGZipMiddleware(app))
    headers = _header_dict(messages[0])
    assert headers[b"content-encoding"] == b"gzip"
    assert b"content-length" not in headers
    assert zlib.decompress(messages[1]["body"], 16 + zlib.MAX_WBITS) == payload
