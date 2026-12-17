"""GZip 注册与 SSE 流式豁免契约。"""

import json

import pytest
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.gzip import GZipMiddleware

from src.kid_app.app import app
from src.kid_app.http_gzip import SelectiveGZipMiddleware
from src.kid_app.maintenance import maintenance_middleware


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
