"""dizical 儿童版 Web 应用"""

import datetime as dt
import json
import os
import re
import sqlite3
import sys
import time
from functools import lru_cache
from pathlib import Path
from typing import Optional, List, Tuple, Dict
from urllib.parse import quote, unquote, urlsplit

_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(_ROOT))

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from src.database import db
from src import practice as practice_module
from src import db_adapter  # Sprint 08: 双后端占位符适配 (conn.execute → db_adapter.execute)
from src.kid_app.subject_info import get_subject_info
from src.kid_app.schemas import PracticeLogRequest  # PR-B: Pydantic 校验
from src.kid_app.duration_fmt import (  # 口径 B + 秒字段注解
    fmt as fmt_dur,
    short as short_dur,
    pick_seconds,
    total_seconds_of_practice,
    write_minutes,
    resolve_request_seconds,
    annotate_item,
    annotate_session,
    annotate_behavior,
    invoke,
)
from src.kid_app.errors import ConflictError, NotFoundError, MaintenanceBlockedError  # Sprint 09 P0-12 (PR-D)
from pydantic import ValidationError

# ─── App ───────────────────────────────────────────────────────────────────
app = FastAPI(title="Bamboo Flute Practice")


def _safe_redirect_target(value: str) -> str:
    target = value or "/"
    probe = target
    while True:
        if (
            not probe.startswith("/")
            or probe.startswith("//")
            or "\\" in probe
            or any(ord(ch) < 0x20 or ord(ch) == 0x7f for ch in probe)
        ):
            return "/"
        decoded = unquote(probe)
        if decoded == probe:
            break
        probe = decoded
    parsed = urlsplit(target)
    if parsed.scheme or parsed.netloc:
        return "/"
    return target


# Sprint 26091201 feat/badge-3d-ccg B-1:
# 启动期跑一次 card_theme 列幂等迁移 (双后端: SQLite 由 src.database._init_tables 触发,
# 这里负责 MySQL 路径 — badge_db.ensure_card_theme_column 检测后端类型自动分流).
@app.on_event("startup")
def _sprint26091201_card_theme_migrate() -> None:
    """启动期: 跨后端确保 achievements.card_theme 列就绪.

    MySQL 启动时不会自动跑 _init_tables (那是 SQLite 单例的逻辑),
    必须显式调 ensure_card_theme_column. 双后端幂等, 重复启动安全.
    """
    try:
        from src.database import db as _db
        from src.kid_app.badge_db import (
            backfill_card_no,
            ensure_card_no_column,
            ensure_card_stars_column,
            ensure_card_theme_column,
            ensure_story_short_column,
            seed_story_short,
        )
        conn = _db._get_connection()
        ensure_card_theme_column(conn)
        ensure_card_stars_column(conn)  # dad image#9/4
        # sprint 26091301 B1: 图鉴编号列 + 启动期幂等回填 (只填 NULL 行, 可重复跑)
        ensure_card_no_column(conn)
        backfill_card_no(conn)
        # sprint 26091401 F1: 卡背「典故·短板」列 (≤60 字) + 幂等播种
        #   (文案源 = src/kid_app/badge_story_short.json, 随包部署; 无文件则 no-op)
        ensure_story_short_column(conn)
        seed_story_short(conn)
    except Exception as e:
        # 启动期不能因迁移失败挂掉 — 后续 INSERT/SELECT 路径会再尝试
        import logging as _logging
        _logging.getLogger(__name__).warning(
            f"启动期 card_theme 迁移失败 (后续会重试): {e}"
        )


# P0 (sprint-26101302, 2026-10-13): COS 自检 —— 必须在服务进程里实测。
# 解释器漂移 (uvicorn 走 /opt/homebrew 的 3.14, 而 COS SDK 装在 .venv) 会让 qcloud_cos
# 静默 MISSING ⇒ is_available=False ⇒ 图静默回落 static ⇒ 每张图都要 PR+deploy。
# 用 print 不用 logger: uvicorn --log-level warning 会吃掉 logger.info (start-prod.sh 就是 warning)。
@app.on_event("startup")
def _sprint26101302_cos_selfcheck() -> None:
    try:
        from src.kid_app import badge_draft
        from src.kid_app.cos_client import cos_uploader, sdk_version

        bucket_set = bool(cos_uploader.bucket and cos_uploader.secret_id and cos_uploader.secret_key)
        print(
            f"[cos-selfcheck] qcloud_cos={sdk_version()} credentials_set={bucket_set} "
            f"is_available={cos_uploader.is_available} BADGE_STORE={os.getenv('BADGE_STORE', 'AUTO')} "
            f"storage_mode={badge_draft.storage_mode()}",
            flush=True,
        )
    except Exception as e:  # noqa: BLE001 (自检失败不许影响启动)
        print(f"[cos-selfcheck] FAILED: {e!r}", flush=True)


# Sprint 26082804: Reviewer 写操作全局拦截 middleware
# 无论是否在 PUBLIC 列表, 只要携带 reviewer 身份且尝试写操作, 一律 403
@app.middleware("http")
async def reviewer_write_guard(request, call_next):
    if request.method in ("POST", "PUT", "DELETE", "PATCH"):
        path = request.url.path
        # 排除公开登录/认证端点
        if any(path.startswith(p) for p in (
            "/api/minip/verify-pin",
            "/api/auth/login",
            "/login",
            "/admin/login",
        )):
            return await call_next(request)
        # 优先 mp session (X-Mp-Session header)
        from src.kid_app.auth import get_mp_current_user, get_current_user
        user = await get_mp_current_user(request)
        if not user:
            # fallback web cookie
            user = await get_current_user(request)
        if user and user.get("role") == "reviewer":
            from fastapi.responses import JSONResponse as _JR
            return _JR(
                {"ok": False, "error": "reviewer_read_only",
                 "message": "审核员账号只读预览模式,无法修改数据"},
                status_code=403,
            )
    return await call_next(request)


# Sprint 26081003: 路由守卫 middleware
# 公开路径不拦, 其他都要 get_current_user 有效才放行
@app.middleware("http")
async def _auth_guard_middleware(request, call_next):
    from src.kid_app.auth import get_current_user
    path = request.scope.get("path") or request.url.path
    PUBLIC = (
        path == "/login" or path == "/change-password" or path == "/admin-login" or path == "/gsap-demo"
        or path == "/admin/reset-password" or path.startswith("/admin/reset-password?")  # Sprint v3.3.2 dad 应急重置
        or path.startswith("/static/") or path.startswith("/favicon")
        or path.startswith("/api/auth/")
        or path.startswith("/api/admin/reset-password")  # Sprint v3.3.2 dad 应急重置 API (走 PIN)
        or path.startswith("/api/__maintenance__") or path.startswith("/health")
        or path.startswith("/api/admin/whitelist")
        # 注 (P0b audit 2026-10-13): /config/api/ 是历史公开白名单 —— 会写盘/传 COS 的端点
        # 必须在端点内自查鉴权。范例: routes/badge_workflow.api_upload_draft_image
        # (默认拒绝, 机器 X-Badge-Push-Token 或 dad 守门)。新增写端点请照此办理。
        or path.startswith("/config/api/") or path == "/config/users"
        or path == "/config/users/verify"  # Sprint 26082901: PIN 页面解锁 POST, 自身 PIN+CSRF+限流校验
        or path == "/config/records"  # 2026-08-17: deprecated 页面, 立刻 302 → /config/practice-log?tab=stats (无需登录, 任何未登录点击都跳走)
        or path == "/accept-invite" or path.startswith("/accept-invite?")  # Q7 邀请公开页
        # Sprint 26082801: 小程序专用 API (verify-pin / apply-access) + 业务 API 豁免 (不依赖 web session cookie)
        or path.startswith("/api/minip/")
        or path.startswith("/api/streak")
        or path.startswith("/api/today-stats")
        or path.startswith("/api/lessons/upcoming")
        or path.startswith("/api/lessons")
        or path.startswith("/api/bless-pool")
        or path.startswith("/api/achievements")
        or path.startswith("/api/items")
        or path.startswith("/api/practices/")
        # 只放行读：PUT/DELETE 落在下面的角色检查里（未登录 401，非 student/dad 403）
        or (request.method == "GET" and (
            path == "/api/practice-sessions" or path.startswith("/api/practice-sessions/")
        ))
        # Sprint 26091101 feat/badge-3d-ccg: 徽章领取 API kid-facing 弹窗数据源
        # 跟 /api/achievements 同级公开, kid app 直接调
        or path.startswith("/api/badge/unclaimed")
        or path.startswith("/api/badge/claim")
    )
    if PUBLIC:
        return await call_next(request)
    if request.method == "OPTIONS":
        return await call_next(request)
    user = await get_current_user(request)
    if not user:
        if path.startswith("/api/"):
            from fastapi.responses import JSONResponse as _JR
            return _JR({"ok": False, "error": "未登录"}, status_code=401)
        from fastapi.responses import RedirectResponse as _RR
        from urllib.parse import urlencode, quote
        # redirect 用整段地址并编码。Starlette 的 request.url.path 不含查询，
        # 只写 path 会把 ?tab=dsh&theme=light 丢掉，登录后又回到上次记住的深墨。
        q = [(k, v) for k, v in request.query_params.multi_items()
             if (k == "tab" and v in ("dsh", "timer"))
             or (k in ("theme", "skin") and v in ("light", "ink"))]
        target = _safe_redirect_target(path + (("?" + urlencode(q)) if q else ""))
        return _RR(url="/login?redirect=" + quote(target, safe="/"), status_code=302)
    if request.method in ("POST", "PUT", "DELETE") and path.startswith("/api/"):
        if path.startswith("/api/auth/") or path.startswith("/api/admin/")                 or path.startswith("/api/minip/"):
            return await call_next(request)
        if path.startswith("/api/log"):
            if user["role"] in ("student", "dad"):
                return await call_next(request)
            from fastapi.responses import JSONResponse as _JR
            return _JR({"ok": False, "error": "权限不足"}, status_code=403)
        # Sprint 26081005: 女儿可改自己今天的练习 session (PUT/DELETE).
        # 之前 sprint 26081004 拍板收紧到仅 dad, 但 edit/delete 自己今天的
        # session 是高频合法操作. 单家庭场景, 女儿理论能改别人 session
        # 风险低. TODO: 加 created_by_user_id 字段 + owner check.
        if path.startswith("/api/practice-sessions/") and request.method in ("PUT", "DELETE"):
            if user["role"] in ("student", "dad"):
                return await call_next(request)
            from fastapi.responses import JSONResponse as _JR
            return _JR({"ok": False, "error": "权限不足"}, status_code=403)
        if user["role"] != "dad":
            from fastapi.responses import JSONResponse as _JR
            return _JR({"ok": False, "error": "权限不足"}, status_code=403)
    return await call_next(request)


# PR-D: 同 item + 同 minutes 5s 内防重窗口 (防双击 / 网络重传导致 2 条 session).
# 进程级 dict, 路由层 _dedup_practice_log() 入口检查; 不下到 middleware 改 body.
# Sprint 09 P0-2: 5s → 10s, 防小程序 callContainer 8s timeout + HTTP fallback race 双发
_DEDUP_WINDOW_SECONDS = 10
_dedup_cache: Dict[tuple, tuple] = {}


def _dedup_key(date: str, item_id: int, minutes: int,
               tempo_bpm: int = 0, content: str = "",
               practice_at: str = "", reps: Optional[int] = None,
               seconds: Optional[int] = None) -> tuple:
    """时长槽用秒。没带 seconds 时用 minutes*60，这样 10 秒和 50 秒不会互相挡，
    旧客户端同 5 分钟仍互相挡，且 seconds=300 与没带秒的 minutes=5 算同一次。
    reps: None 与漏传相同, 数字不同则不算同一次打卡.
    """
    reps_key = None if reps is None else int(reps)
    dur = int(seconds) if seconds is not None else int(minutes or 0) * 60
    return (date, int(item_id), dur, int(tempo_bpm or 0),
            content or "", practice_at or "", reps_key)


def _check_dedup(date: str, item_id: int, minutes: int,
                 tempo_bpm: int = 0, content: str = "",
                 practice_at: str = "", reps: Optional[int] = None,
                 seconds: Optional[int] = None) -> Optional[dict]:
    """窗口内同 key 重复 → 返回缓存 response JSON.

    2026-08-01 fix: 把 tempo_bpm / content / practice_at 加进 dedup key,
    解决 1 科目录 8 条 session 都被屏蔽的 bug (原 key 只看 minutes, 8 条同 5min 全算重复).
    2026-09-30: 时长槽从整数分钟改成秒, 10 秒与 50 秒不再互相挡.
    副作用: 防双击/网络重传仍有效 (同一前端同一时刻连续 POST 仍被屏蔽).
    """
    if not date or not (item_id and minutes):
        return None
    key = _dedup_key(date, item_id, minutes, tempo_bpm, content, practice_at, reps, seconds)
    cached = _dedup_cache.get(key)
    if cached and (time.time() - cached[0]) < _DEDUP_WINDOW_SECONDS:
        return cached[1]
    return None


def _record_dedup(date: str, item_id: int, minutes: int, body_json: dict,
                   tempo_bpm: int = 0, content: str = "",
                   practice_at: str = "", reps: Optional[int] = None,
                   seconds: Optional[int] = None) -> None:
    """记录去重 key → response JSON. 时长槽用秒 (见 _dedup_key)."""
    if not date or not (item_id and minutes):
        return
    key = _dedup_key(date, item_id, minutes, tempo_bpm, content, practice_at, reps, seconds)
    _dedup_cache[key] = (time.time(), body_json)
    if len(_dedup_cache) > 100:
        cutoff = time.time() - _DEDUP_WINDOW_SECONDS
        for k in list(_dedup_cache.keys()):
            if _dedup_cache[k][0] < cutoff:
                del _dedup_cache[k]


# CORS Sprint 09 PR-G: 收紧到 explicit 列表 + dizical-prod-* 子域正则
# 背景: spike 阶段 allow_origins=["*"] 太松, 任何 origin 都能调. 切云前需收紧:
#   - 本地开发 (web/iPad): http://localhost:8765, http://127.0.0.1:8765
#   - 局域网 iPad: http://10.0.0.14:8765, http://172.20.10.2:8765 (Mac 当前 IP)
#   - Tailscale iPad: http://100.67.215.121:8765 (AGENTS.md 写明, 实际 IP 跑 tailscale ip -4)
#   - 公网 dizical-prod-*.run.tcloudbase.com (CloudRun 公网域, 子域)
# 留 fallback: 环境变量 DIZICAL_ALLOW_ALL_ORIGINS=1 时退回 ["*"] (开发者本地放宽)
# 参考 GLM-5 建议 (Reference 2 / 4): 不要过度收紧, 留本地 + iPad + 局域网 + Tailscale.
#       mac app 是 WKWebView 包装 (AGENTS.md), 走同 127.0.0.1:8765, 不需要单独 origin.
#       取消 ["*"] 之前先确保兼容路径不退化.
import os as _os
_ALLOW_ALL = _os.getenv("DIZICAL_ALLOW_ALL_ORIGINS", "") == "1"
if _ALLOW_ALL:
    _cors_origins = ["*"]
    _cors_regex = None
else:
    _cors_origins = [
        "http://localhost:8765",
        "http://127.0.0.1:8765",
        "http://10.0.0.14:8765",
        "http://172.20.10.2:8765",
        "http://100.67.215.121:8765",
    ]
    _cors_regex = r"https://dizical-prod(-[a-z0-9]+)?\.ap-shanghai\.run\.tcloudbase\.com"
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_origin_regex=_cors_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# BaseHTTPMiddleware 会把下游响应变成流式分块，原生 GZipMiddleware 会在流式分支
# 忽略 minimum_size 且误压 PNG；这里按文本类型白名单 + Content-Length 预检后再压缩。
from src.kid_app.http_gzip import SelectiveGZipMiddleware
app.add_middleware(SelectiveGZipMiddleware, minimum_size=1024, compresslevel=6)

# Sprint 08: MAINTENANCE_MODE middleware (只读/维护窗口保护)
# 必须注册在 CORSMiddleware 之后 — FastAPI 后注册先执行, middleware 内部放行 OPTIONS
from starlette.middleware.base import BaseHTTPMiddleware
from src.kid_app.maintenance import maintenance_middleware
app.add_middleware(BaseHTTPMiddleware, dispatch=maintenance_middleware)


# ─── Maintenance status (Sprint 08) ────────────────────────────────────────
from src.kid_app.maintenance import MAINTENANCE_MODE, MAINTENANCE_STARTED_AT, MAINTENANCE_EXPECTED_RESUME

@app.get("/api/__maintenance__")
def maintenance_status():
    """查询当前维护模式 (前端轮询用). 永不拦截. read-only."""
    import datetime as _dt
    started = None
    if MAINTENANCE_STARTED_AT:
        started = _dt.datetime.fromtimestamp(MAINTENANCE_STARTED_AT).strftime("%Y-%m-%d %H:%M:%S")
    return {
        "mode": MAINTENANCE_MODE,
        "started_at": started,
        "expected_resume": MAINTENANCE_EXPECTED_RESUME,
        "writable": MAINTENANCE_MODE == "off",
    }


# ─── Health check (Sprint 09 P0-3: 拆 live + ready) ──────────────────────
@app.get("/health/live")
def health_live():
    """K8s liveness probe: 仅验证 Python 进程存活. 永远 200.
    CloudRun 容器 liveness 失败会触发容器重启, 不应被 DB 状态影响."""
    return {"status": "alive"}


def _cos_health() -> dict:
    """P0 (sprint-26101302): COS 可用性信息 —— 只进响应体, **不参与 status 判定**.

    COS 是可选依赖 (不可用时图回落 static, 系统仍可用), 塞进 ready 判定会让 CloudRun
    因一个可选依赖把实例摘出流量池 (503)。所以这里的字段永远不会改变返回码。
    """
    try:
        from src.kid_app import badge_draft
        from src.kid_app.cos_client import cos_uploader, sdk_version

        return {
            "cos_ok": bool(cos_uploader.is_available),
            "cos_sdk": sdk_version(),
            "badge_store": badge_draft.storage_mode(),
        }
    except Exception as e:  # noqa: BLE001
        return {"cos_ok": False, "cos_sdk": f"error: {e!r}", "badge_store": "unknown"}


@app.get("/health/ready")
def health_ready():
    """K8s readiness probe: 验证 DB 可达 + 业务 smoke test.
    CloudRun readiness 失败会从流量池摘掉该实例, 但不重启."""
    db_status = "ok"
    db_error = None
    record_count = 0
    try:
        lessons = db.get_all_lessons()
        record_count = len(lessons)
    except Exception as e:
        db_status = "error"
        db_error = str(e)
        return {
            "status": "not_ready",
            "service": "dizical",
            "env": os.getenv("ENV", "unknown"),
            "database": db_status,
            "db_error": db_error,
            "lesson_count": 0,
            "timestamp": dt.datetime.utcnow().isoformat() + "Z",
            **_cos_health(),
        }, 503

    return {
        "status": "ok",
        "service": "dizical",
        "env": os.getenv("ENV", "unknown"),
        "database": db_status,
        "db_error": db_error,
        "lesson_count": record_count,
        "timestamp": dt.datetime.utcnow().isoformat() + "Z",
        **_cos_health(),
    }


@app.get("/health")
def health():
    """向后兼容: 等同 /health/ready. Sprint 09 前 K8s 用这个, 新部署应改 /health/live."""
    return health_ready()

static_path = Path(__file__).parent / "static"
if static_path.exists():
    app.mount("/static", StaticFiles(directory=str(static_path)), name="static")

# Mount uploads (assignment images, styled cards)
_uploads_path = _ROOT / "data" / "uploads"
_uploads_path.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(_uploads_path)), name="uploads")

# Mount reports (monthly practice report PNG)
_reports_path = _ROOT / "data" / "reports"
if _reports_path.exists():
    app.mount("/data/reports", StaticFiles(directory=str(_reports_path)), name="reports")

# ─── 模板渲染 ───────────────────────────────────────────────────────────────
from jinja2 import Environment, FileSystemLoader

_env = Environment(loader=FileSystemLoader(Path(__file__).parent / "templates"))

def render(tpl, **kwargs):
    template = _env.get_template(tpl + ".html")
    return template.render(**kwargs)


# ─── 练习助手 (dsh) 版本号 ─────────────────────────────────────────────────
# 唯一真相源 = practice-dsh.html 里的 DSH_VERSION 常量。X-Dsh-Build 响应头与
# iframe 的 ?v= 缓存绕过参数都从它派生，改版本号只需改模板一处。
_DSH_TPL = Path(__file__).parent / "templates" / "practice-dsh.html"
# 锚定行首（可缩进）：注释里出现的旧版本号不参与匹配。pattern 与
# scripts/_sync_cloudrun_deploy.py 字节相同，否则 build-info.json 会与响应头对不上。
_DSH_VERSION_RE = re.compile(r"^\s*var DSH_VERSION = '([^']+)'", re.MULTILINE)


@lru_cache(maxsize=8)
def _dsh_version_cached(path: str, mtime_ns: int, ctime_ns: int, size: int) -> str:
    # 读失败不在这里兜底：lru_cache 不缓存异常，让下一次请求重新尝试，
    # 否则「模板存在但暂时读不了」会把 unknown 粘到 mtime/size 变化为止。
    text = Path(path).read_text(encoding="utf-8")
    m = _DSH_VERSION_RE.search(text)
    return m.group(1) if m else "unknown"


def dsh_version() -> str:
    """练习助手版本号，如 'v3.24'。解析失败降级为 'unknown'，不影响页面渲染。

    模板 1.08MB，每次请求全文重读要 1.7ms，故按 (路径, mtime, ctime, 大小) 缓存。
    ctime 一并入 key：保留 mtime 的拷贝方式换文件后 mtime 不变，
    只有 ctime 能反映「inode 变过」，否则版本号升版可能读不到新值。
    """
    try:
        st = _DSH_TPL.stat()
    except OSError:
        return "unknown"
    try:
        return _dsh_version_cached(str(_DSH_TPL), st.st_mtime_ns, st.st_ctime_ns, st.st_size)
    except OSError:
        return "unknown"


def dsh_cache_bust() -> str:
    """iframe 的 ?v= 缓存绕过参数：直接透出版本号（'v3.24' -> 'v3.24'）。

    早先用 re.sub 只留数字，'v3.24' / 'v3.2.4' / 'v3.24-beta' 会撞成同一个
    '324'，升版后浏览器仍拿旧缓存。quote 无损且只输出 URL 安全字符，
    practice.html 是 autoescape=False 环境，这里同时钉死注入面。
    """
    return quote(dsh_version(), safe="")


# ─── 数据 helpers ───────────────────────────────────────────────────────────
def child_name():
    try:
        return db.get_setting("child_name") or "YoYo"
    except Exception:
        return "YoYo"


# ─── Badge URL cache (PR-B 2026-06-12, 取代 BADGE_URLS / BADGE_FILES dict) ──
# 设计: dict 写死是 wiki 5/21 踩坑的根因 (两处 dict 必须同步). PR-B 改读 DB,
# 加 60s cache (badge 集合稳定). 新 badge 走 badge_generator.commit_badge_to_db
# 末尾 _invalidate_badge_url_cache() 立即生效.

_BADGE_URL_CACHE: dict = {"ts": 0.0, "data": {}}
_BADGE_URL_CACHE_TTL = 60  # 秒


def _invalidate_badge_url_cache() -> None:
    """清 cache. badge_generator.commit_badge_to_db 成功后调, 让新 badge 立刻可见."""
    _BADGE_URL_CACHE["ts"] = 0.0
    _BADGE_URL_CACHE["data"] = {}


def _refresh_badge_url_cache() -> None:
    """从 achievement_badges 表刷一次 is_current=1 的全部 url."""
    with db._get_connection() as conn:
        # fix/achievements-mysql-conn (2026-07-24): MySQL conn 没 .execute() shortcut, 用 cursor
        cur = conn.cursor()
        cur.execute(
            "SELECT achievement_id, url FROM achievement_badges WHERE is_current = 1"
        )
        _BADGE_URL_CACHE["data"] = {row[0]: row[1] for row in cur.fetchall()}
        _BADGE_URL_CACHE["ts"] = time.time()


def get_badge_url(aid: str, default: str = "/static/badges/medal_badge.png") -> str:
    """返回当前生效的 badge url. 取代 BADGE_URLS / BADGE_FILES dict.

    Args:
        aid: achievement_id (e.g. "streak_7")
        default: cache miss 时的兜底图 (跟原 dict.get 行为一致)

    Returns:
        url 路径 (/static/badges/xxx.png) 或 default
    """
    now = time.time()
    if now - _BADGE_URL_CACHE["ts"] > _BADGE_URL_CACHE_TTL:
        _refresh_badge_url_cache()
    return _BADGE_URL_CACHE["data"].get(aid, default)


def _get_current_season(conn) -> dict:
    """查 weekly_assignments 最新 stage_order + stage_start + stage_end.

    Returns:
        {"order": int, "start": "YYYY-MM-DD", "end": "YYYY-MM-DD"}
        没数据返 {} (template 处理空态)
    """
    cur = db_adapter.execute(conn,
        "SELECT stage_order, stage_start, stage_end FROM weekly_assignments "
        "ORDER BY stage_order DESC LIMIT 1"
    )
    row = cur.fetchone()
    if not row:
        return {}
    order, start, end = row
    # fix-2026-08-07 sprint 26080702 follow-up: MySQL DATE 返 datetime 对象
    # 强制 str()[:10] 取 'YYYY-MM-DD' (避免 'YYYY-MM-DD 00:00:00' 默认时间泄露)
    return {
        "order": order,
        "start": str(start)[:10] if start else "",
        "end": str(end)[:10] if end else "",
    }

def week_start_of(today):
    return today - dt.timedelta(days=today.weekday())

def streak_days():
    """从昨天往前数，连续每天有练习的天数。今天没练不影响计数。"""
    today = dt.date.today()
    days = 0
    d = today - dt.timedelta(days=1)  # 从昨天开始，不要求今天必须练
    for _ in range(365):
        p = db.get_daily_practice(d)
        if p and p.get("total_minutes", 0) > 0:
            days += 1
            d -= dt.timedelta(days=1)
        else:
            break
    return days

def total_practice_minutes():
    conn = db._get_connection()
    cur = db_adapter.execute(conn, 
        "SELECT COALESCE(SUM(total_minutes), 0) FROM daily_practices WHERE date >= ?",
        (dt.date(2020, 1, 1).isoformat(),)
    )
    return cur.fetchone()[0]


def _as_date(v):
    """统一日期类型: MySQL 返 datetime / SQLite 返 str → 都转 date.

    P0-2026-08-06: 切云后 daily_practices.date 是 datetime 对象,
    与 date 运算/比较会 TypeError. 统一在此归一化.
    """
    if v is None:
        return None
    if isinstance(v, dt.date) and not isinstance(v, dt.datetime):
        return v
    if isinstance(v, dt.datetime):
        return v.date()
    return dt.date.fromisoformat(str(v)[:10])


def _calc_max_consecutive_streak():
    """计算历史最长连续练习天数（断掉后重新接上也能恢复）"""
    today = dt.date.today()
    practices = db.get_daily_practices_in_range(dt.date(2020, 1, 1), today)

    # 只遍历有练习的日期，而非逐日遍历整个时间范围
    practice_dates = sorted(
        _as_date(p["date"]) for p in practices if p.get("total_minutes", 0) > 0
    )

    if not practice_dates:
        return 0

    max_streak = 0
    cur_streak = 0
    prev_date = None

    for d in practice_dates:
        if prev_date is None:
            cur_streak = 1
        elif (d - prev_date).days == 1:
            cur_streak += 1
        else:
            cur_streak = 1
        max_streak = max(max_streak, cur_streak)
        prev_date = d

    return max_streak


def _calc_current_streak():
    """计算最近一次断掉之后的连续练习天数。
    从最后一次有练习的日期往前倒查，遇0即停。
    今天没练不影响——以昨天为终点计算。"""
    today = dt.date.today()
    practices = db.get_daily_practices_in_range(dt.date(2020, 1, 1), today)
    day_mins = {_as_date(p["date"]): p.get("total_minutes", 0) for p in practices}

    if not day_mins:
        return 0

    # 从昨天开始往前倒查（今天可能没练）
    d = today - dt.timedelta(days=1)
    cur_streak = 0
    while d >= min(day_mins.keys()):
        if day_mins.get(d, 0) > 0:
            cur_streak += 1
            d -= dt.timedelta(days=1)
        else:
            break
    return cur_streak


def _calc_peak_week():
    """返回 (peak_mins, peak_label) peak_label='YYYY-MM-DD ~ YYYY-MM-DD'"""
    assignments = db.get_weekly_assignments_in_range(
        dt.date(2020, 1, 1), dt.date.today() + dt.timedelta(days=30)
    )
    if not assignments:
        return 0, ""

    best_mins = 0
    best_label = ""
    for a in assignments:
        ss = a.get("stage_start")
        se = a.get("stage_end")
        if not ss or not se:
            continue
        start = dt.date.fromisoformat(ss) if isinstance(ss, str) else (ss.date() if hasattr(ss, "date") else ss)
        end = dt.date.fromisoformat(se) if isinstance(se, str) else (se.date() if hasattr(se, "date") else se)
        practices = db.get_daily_practices_in_range(start, end)
        mins = sum(p.get("total_minutes", 0) for p in practices)
        if mins > best_mins:
            best_mins = mins
            best_label = f"{ss} ~ {se}"
    return best_mins, best_label


def _calc_peak_month():
    """返回 (peak_mins, peak_label) peak_label='YYYY年MM月'"""
    today = dt.date.today()
    start_year = 2020

    best_mins = 0
    best_label = ""
    for year in range(start_year, today.year + 2):
        for month in range(1, 13):
            if year == today.year and month > today.month:
                break
            if year == start_year and month < 1:
                continue
            sm = dt.date(year, month, 1)
            if month == 12:
                em = dt.date(year + 1, 1, 1) - dt.timedelta(days=1)
            else:
                em = dt.date(year, month + 1, 1) - dt.timedelta(days=1)
            practices = db.get_daily_practices_in_range(sm, em)
            mins = sum(p.get("total_minutes", 0) for p in practices)
            if mins > best_mins:
                best_mins = mins
                best_label = f"{year}年{month}月"
    return best_mins, best_label


def _get_current_week_range():
    """返回当前周（基于最近的 weekly_assignment）的 stage_start, stage_end"""
    today = dt.date.today()
    # 找包含今天的 weekly_assignment
    assignments = db.get_weekly_assignments_in_range(
        today - dt.timedelta(days=30), today + dt.timedelta(days=30)
    )
    for a in assignments:
        ss = a.get("stage_start")
        se = a.get("stage_end")
        if not ss or not se:
            continue
        start = dt.date.fromisoformat(ss) if isinstance(ss, str) else (ss.date() if hasattr(ss, "date") else ss)
        end = dt.date.fromisoformat(se) if isinstance(se, str) else (se.date() if hasattr(se, "date") else se)
        if start <= today <= end:
            return start, end
    # fallback: calendar week
    ws = today - dt.timedelta(days=today.weekday())
    we = ws + dt.timedelta(days=6)
    return ws, we


def _week_progress():
    """本周练习进度：返回 (pct, text)"""
    start, end = _get_current_week_range()
    today = dt.date.today()
    # 不超出今天
    end = min(end, today)
    if end < start:
        return 0, "0/7 天"
    practices = db.get_daily_practices_in_range(start, end)
    days = len([p for p in practices if p.get("total_minutes", 0) > 0])
    goal = 7
    pct = min(int(days / goal * 100), 100)
    return pct, f"{days}/{goal} 天"


def _calc_yesterday_seconds(days_ago: int = 1) -> int:
    d = dt.date.today() - dt.timedelta(days=days_ago)
    return total_seconds_of_practice(db.get_daily_practice(d))


def _calc_total_all_time():
    """所有练习记录的总累计分钟数"""
    conn = db._get_connection()
    row = db_adapter.execute(conn, "SELECT COALESCE(SUM(total_minutes), 0) FROM daily_practices").fetchone()
    return row[0] if row else 0


def _calc_week_peak():
    """历史单周日累计时长最高值（自然周）"""
    conn = db._get_connection()
    rows = db_adapter.execute(conn, """
        SELECT date, total_minutes FROM daily_practices
        WHERE total_minutes > 0
        ORDER BY date
    """).fetchall()
    if not rows:
        return 0
    # 按自然周聚合
    from collections import defaultdict
    week_totals = defaultdict(int)
    for d_str, mins in rows:
        d = dt.date.fromisoformat(d_str)
        # 该天所在自然周的周一
        monday = d - dt.timedelta(days=d.weekday())
        week_totals[monday] += mins
    return max(week_totals.values()) if week_totals else 0


def _calc_month_peak():
    """历史单月日累计时长最高值"""
    conn = db._get_connection()
    rows = db_adapter.execute(conn, """
        SELECT date, total_minutes FROM daily_practices
        WHERE total_minutes > 0
        ORDER BY date
    """).fetchall()
    if not rows:
        return 0
    from collections import defaultdict
    month_totals = defaultdict(int)
    for d_str, mins in rows:
        d = dt.date.fromisoformat(d_str)
        month_key = (d.year, d.month)
        month_totals[month_key] += mins
    return max(month_totals.values()) if month_totals else 0


def _calc_top_items(conn: sqlite3.Connection,
                    start: dt.date,
                    end: dt.date,
                    limit: int = 2) -> list[tuple[str, int]]:
    """指定日期范围内，按科目聚合取前N名。

    Sprint 08: 原实现用 SQLite 专有 json_each/json_extract, MySQL 不兼容。
    数据量小 (≤ 365 行/年), 改为纯 Python 聚合, 双后端一致。
    """
    import json as _json
    item_id_to_name = {}
    cur = db_adapter.execute(
        conn,
        "SELECT item_id, name FROM practice_items WHERE is_archived = 0")
    for r in cur.fetchall():
        item_id_to_name[int(r[0])] = r[1]

    totals: Dict[int, int] = {}
    cur = db_adapter.execute(
        conn,
        "SELECT items FROM daily_practices WHERE date >= ? AND date <= ?",
        (start.isoformat(), end.isoformat()))
    for (items_raw,) in cur.fetchall():
        if not items_raw:
            continue
        try:
            items = _json.loads(items_raw) if isinstance(items_raw, str) else items_raw
        except Exception:
            continue
        for it in items:
            if not isinstance(it, dict):
                continue
            iid = it.get("item_id")
            if iid is None:
                continue
            # 展示用秒相加。秒缺省时等于 minutes*60，名次与按分钟排一致。
            sec = pick_seconds(it.get("seconds"), it.get("minutes", 0) or 0)
            totals[int(iid)] = totals.get(int(iid), 0) + sec

    ranked = sorted(((totals[iid], item_id_to_name.get(iid, f"#{iid}"))
                     for iid in totals if totals[iid] > 0), reverse=True)
    return [(name, sec) for sec, name in ranked[:limit]]


def _calc_last_practice_top(limit: int = 2) -> dict:
    """最近一次有练习的TOP项目。

    返回 {date, top1_name, top1_mins, top2_name, top2_mins}
    date: 日期标签文字（昨天/今天/MM-DD）；无可用记录时 date="暂无"，name=""，mins=0
    """
    import sqlite3
    conn = db._get_connection()

    # 找最近一次有练习的日期
    row = db_adapter.execute(conn, """
        SELECT date FROM daily_practices
        WHERE total_minutes > 0
        ORDER BY date DESC LIMIT 1
    """).fetchone()
    if not row:
        return {"date": "暂无", "top1_name": "", "top1_mins": 0,
                "top2_name": "", "top2_mins": 0}

    d = _as_date(row[0])
    if d is None:
        return {"date": "暂无", "top1_name": "", "top1_mins": 0,
                "top2_name": "", "top2_mins": 0}
    items = _calc_top_items(conn, d, d, limit)  # [(name, mins), ...]

    # 日期标签
    today = dt.date.today()
    if d == today - dt.timedelta(days=1):
        date_label = "昨天"
    elif d == today:
        date_label = "今天"
    else:
        date_label = d.strftime("%m-%d")

    return {
        "date": date_label,
        "top1_name": items[0][0] if len(items) > 0 else "",
        "top1_mins": items[0][1] if len(items) > 0 else 0,
        "top2_name": items[1][0] if len(items) > 1 else "",
        "top2_mins": items[1][1] if len(items) > 1 else 0,
    }


def _calc_week_top(limit: int = 2) -> dict:
    """本周练习TOP项目。返回 {date, top1_name, top1_mins, top2_name, top2_mins}"""
    import sqlite3
    conn = db._get_connection()
    today = dt.date.today()
    ws = today - dt.timedelta(days=today.weekday())
    items = _calc_top_items(conn, ws, today, limit)
    return {
        "date": "本周",
        "top1_name": items[0][0] if len(items) > 0 else "",
        "top1_mins": items[0][1] if len(items) > 0 else 0,
        "top2_name": items[1][0] if len(items) > 1 else "",
        "top2_mins": items[1][1] if len(items) > 1 else 0,
    }


def _calc_month_top(limit: int = 2) -> dict:
    """本月练习TOP项目。返回 {date, top1_name, top1_mins, top2_name, top2_mins}"""
    import sqlite3
    conn = db._get_connection()
    today = dt.date.today()
    ms = dt.date(today.year, today.month, 1)
    items = _calc_top_items(conn, ms, today, limit)
    return {
        "date": f"{today.month}月",
        "top1_name": items[0][0] if len(items) > 0 else "",
        "top1_mins": items[0][1] if len(items) > 0 else 0,
        "top2_name": items[1][0] if len(items) > 1 else "",
        "top2_mins": items[1][1] if len(items) > 1 else 0,
    }


def _calc_week_mins_and_days():
    today = dt.date.today()
    ws = today - dt.timedelta(days=today.weekday())
    practices = db.get_daily_practices_in_range(ws, today)
    mins = sum(p.get("total_minutes", 0) for p in practices)
    days = len([p for p in practices if p.get("total_minutes", 0) > 0])
    return mins, days


def _calc_month_mins_and_days():
    today = dt.date.today()
    start = dt.date(today.year, today.month, 1)
    if today.month == 12:
        end = dt.date(today.year + 1, 1, 1) - dt.timedelta(days=1)
    else:
        end = dt.date(today.year, today.month + 1, 1) - dt.timedelta(days=1)
    end = min(end, today)
    practices = db.get_daily_practices_in_range(start, end)
    mins = sum(p.get("total_minutes", 0) for p in practices)
    days = len([p for p in practices if p.get("total_minutes", 0) > 0])
    return mins, days


def _ring_diff(current, previous, unit="天", ref_period="上周", as_seconds=False):
    """计算环比差异文字（自然中文）: (diff_text, is_positive)
    ref_period: 对比周期文字，默认"上周"；可传"4月"等上月名称
    as_seconds: current/previous 是秒，差值按口径 B 写（0 秒不出现「0秒」）。
    """
    if previous == 0:
        return "", False
    diff = current - previous
    if diff == 0:
        return f"与{ref_period}持平", False
    direction = "多" if diff > 0 else "少"
    if unit == "分":
        label = fmt_dur(abs(diff)) if as_seconds else f"{abs(diff)}分钟"
        if as_seconds and not label:
            return f"与{ref_period}持平", False
        return f"比{ref_period}{direction}{label}", diff > 0
    else:
        return f"比{ref_period}{direction}{abs(diff)}天", diff > 0


def _milestone_html(category: Optional[str] = None, sort_by_achieved_at: bool = True):
    """生成勋章展示区 HTML

    - category=None: 所有成就（/badges 页面用）
    - category='seasonal': 仅赛季型（achievements tab 的 card-milestones 用）
    - category='milestone': 仅里程碑型（成就殿堂用）

    milestone 类型：已解锁全部展示，未解锁只展示最接近达成的 1 个
    seasonal 类型：全部展示（按达成状态分组）
    """
    import src.practice as _pm

    conn = db._get_connection()

    # ── 统一 calc_all() ───────────────────────────────────────────
    from src.achievement_definitions import calc_all
    results = calc_all()   # dict[aid] → CalcResult

    # ── 读 achievements 表元数据 ──────────────────────────────────
    # Sprint 26091302 feat/badge-3d-ccg B6 F3: 增补 card_theme, card_stars, card_no.
    #   card_no 由 PR #324(B1) 引入, 本分支可能尚未有该列; 用 sqlite3.Row.keys() 检测
    #   (sqlite3.Row 是 dict-like, ach.get() 也会返 None, 但 .keys() 直接判定 schema).
    # sprint 26091401 F1: card_no / story_short 按表实际列拼进 SELECT (缺列就不引用,
    #   页面不因迁移未完成 500). 老代码 has_card_no 判的列根本没进 SELECT → 恒 False,
    #   图鉴列表编号全显示 '—' (本 PR 一并修).
    _opt_cols = _ach_optional_cols(conn, "card_no", "story_short")
    cur = db_adapter.execute(conn,
        "SELECT id, name, type, category, stat_logic, description, threshold, "
        "unlocked_template, placeholder, cond_text, "
        "unlock_strategy, achieved_at_override, card_theme, card_stars"
        + "".join(", " + _c for _c in _opt_cols)
        + " FROM achievements"
        + (" WHERE category = ?" if category else "")
        + " ORDER BY sort_order",
        ((category,) if category else ()))
    cols = [d[0] for d in cur.description]
    has_card_no = "card_no" in cols
    has_story_short = "story_short" in cols
    ach_rows = [dict(zip(cols, row)) for row in cur.fetchall()]

    # ── 分离已解锁 / 未解锁 (PR-B: badge_url 改读 DB + cache 60s) ──
    unlocked_list = []
    locked_list = []   # (ratio, card_html)

    for ach in ach_rows:
        aid = ach["id"]
        res = results.get(aid)
        if res is None:
            continue

        # V2.6 (2026-06-16) feat/badge-achieved-at-override:
        # 纪念章/表彰型徽章不走 calc, 直接读 achievement_stats.achieved + achievements.achieved_at_override
        # 触发条件: (a) unlock_strategy ∈ {'immediate','manual'} (PR #101 + 2026-10-20 manual), 或 (b) achieved_at_override 非 NULL
        from src.achievement_definitions import commemorative_result, is_commemorative_badge
        is_commemorative = is_commemorative_badge(ach)
        if is_commemorative:
            # P0-2026-08-06: 切云后 MySQL 不认 `?` 占位符 → 走统一入口自动转 %s
            cur = db_adapter.execute(conn,
                "SELECT achieved, achieved_at FROM achievement_stats WHERE achievement_id=?", (aid,))
            # 口径统一在 achievement_definitions.commemorative_result:
            # override 优先 → stats.achieved='Y' 解锁 (manual 显示颁发时间) → 否则恒锁定
            res = commemorative_result(ach, cur.fetchone())

        achieved = res.achieved
        cv = res.computed_value
        threshold = ach.get("threshold")
        badge_url = get_badge_url(aid)  # PR-B: 取代 BADGE_URLS.get(aid, ...)

        # seasonal 类型 ratio=achieved（不显示进度条）
        if threshold and threshold > 0 and cv is not None:
            ratio = cv / threshold if not achieved else 1.0
        elif achieved:
            ratio = 1.0
        else:
            ratio = 0.0

        # ── 过滤"日期型 seasonal 徽章"（card-milestones 仅展示当年内可解锁/已解锁）──
        # 规则：从 stat_logic 提取 exists_practice_on_YYYY_MM_DD 模式：
        #   1) 未解锁 + (y,mo,d) != (today.year,today.month,today.day) → 隐藏
        #      （只有当天能解锁；不是当天/不是那年都不展示）
        #   2) 已解锁 + 解锁年 != 今年 → 隐藏
        #      （去年 6-1 解锁的 lucky_61_2026，到 2027-01-01 起不再展示，
        #       避免列表里堆历年已解锁的节日徽章）
        # 总之：节日徽章只在解锁年（已解锁）或目标年（未解锁）的当月展示。
        if category == "seasonal":
            import re as _re
            from datetime import date as _date
            m = _re.search(r"exists_practice_on_(\d{4})_(\d{2})_(\d{2})", ach.get("stat_logic", ""))
            if m:
                y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
                today_d = _date.today()
                if not achieved:
                    # 未解锁：只在目标日期 == 当天才显示
                    if (y, mo, d) != (today_d.year, today_d.month, today_d.day):
                        continue
                else:
                    # 已解锁：只在解锁年内显示
                    if y != today_d.year:
                        continue

        # Sprint 26091302 B6 F3: 传 card_theme/card_stars/card_no 真值给 builder (空也传, 模板据 dataset 决定)
        # B6 fix: 空主题/星级走 resolve_* 兜底 (type/category 映射), 与 /badges 页口径一致 —
        #   否则本页 NULL 全落 'azure'/3, 与 badges 页的 type 兜底配色不一致。
        #   (局部 import, 与 badges_page 同风格)
        from src.kid_app.badge_theme import resolve_card_stars, resolve_card_theme
        card_html = _build_milestone_card(
            aid, ach["name"], ach["type"], ach["description"],
            badge_url, achieved, cv, threshold, res.condition, ach.get("cond_text") or "",
            # B6 fix: 跟 /badges 页口径统一 — 空主题/星级走 resolve_* 兜底 (type/category 映射),
            #   否则本页 NULL 全落 'azure'/3, 与 badges 页的 type 兜底配色不一致.
            card_theme=resolve_card_theme(
                badge_type=ach.get("type"),
                card_theme=ach.get("card_theme"),
                category=ach.get("category"),
            ),
            card_stars=resolve_card_stars(
                card_stars=ach.get("card_stars"),
                badge_type=ach.get("type"),
                category=ach.get("category"),
            ),
            card_no=ach.get("card_no") if has_card_no else None,
            # F1: 卡背「典故·短板」(无值 → data-story-short='' → 前端回落长典故)
            story_short=ach.get("story_short") if has_story_short else None,
        )

        achieved_at = res.achieved_at
        achieved_at_str = str(achieved_at or "")

        if achieved:
            unlocked_list.append((achieved_at_str, card_html))
        else:
            locked_list.append((ratio, card_html))

    # milestone: 未解锁只展示最接近的 1 个；seasonal: 展示全部未解锁
    if unlocked_list:
        if sort_by_achieved_at:
            unlocked_list.sort(key=lambda x: x[0], reverse=True)
        unlocked_html = "".join(html for _, html in unlocked_list)
    else:
        unlocked_html = ""

    nearest_html = ""
    if locked_list:
        locked_list.sort(key=lambda x: x[0], reverse=True)
        if category != "seasonal":   # milestone 只展示最接近的 1 个
            locked_list = locked_list[:1]
        nearest_html = "".join(html for _, html in locked_list)

    return unlocked_html + nearest_html


def _ach_optional_cols(conn, *names: str) -> list[str]:
    """返回 achievements 表里已就绪的可选列名 (缺失的不进 SELECT, 避免整页 500).

    sprint 26091401 F1: 列在启动期幂等迁移里补 (ensure_*), 但迁移失败时页面也要能开 —
    老代码把 has_card_no 判在 cols 上却没把 card_no 放进 SELECT, 结果永远判 False
    (图鉴列表编号全显示 '—'). 这里统一按实际列名拼 SELECT.
    """
    from src.kid_app.badge_db import achievements_columns
    have = achievements_columns(conn)
    return [n for n in names if n in have]


def _build_milestone_card(
    ach_id, name, ach_type, desc, badge_url, achieved, cv, threshold,
    condition="", cond_text="",
    card_theme=None, card_stars=None, card_no=None, story_short=None,
):
    """生成单个 milestone 卡片 HTML（对应 .b-card 结构，与 badges 页面一致）

    V2.2 (2026-06-15) feat/badge-cond-text: cond_text 字段独立, modal-cond 3 级 fallback:
    cond (calc) > cond_text (user/AI) > desc (zh_story fallback)

    Sprint 26091302 feat/badge-3d-ccg B6 F3:
      - card_theme/card_stars/card_no 真值写到 data-* 供前端 mount 时读取
      - 卡片内只输出 .ccg-stage-mount 占位 div (不再输出 .b-img/.b-name/.b-lock,
        JS 端 DizicalCCG.mountCard 接管; 锁标走 .ccg-stage.is-locked::after CSS)
    """
    import html as _html
    state_cls = "unlocked" if achieved else "locked"
    locked_flag = "yes" if not achieved else "no"
    cond_safe = _html.escape(condition or "")
    desc_safe = _html.escape(desc or "")
    cond_text_safe = _html.escape(cond_text or "")
    card_theme_safe = _html.escape(str(card_theme) if card_theme is not None else "")
    card_stars_safe = _html.escape(str(card_stars) if card_stars is not None else "")
    card_no_safe = _html.escape(str(card_no) if card_no is not None else "")
    # sprint 26091401 F1: 卡背「典故·短板」— 前端 normalize 走 d.story_short || d.story
    story_short_safe = _html.escape(str(story_short) if story_short is not None else "")

    # 徽章统一用原图，灰化由 .ccg-stage.is-locked CSS filter 处理 (F3: 不再输出 PNG/.b-lock)
    card_badge_url = badge_url

    return (
        f"<div class='b-card {state_cls}' "
        f"data-id='{_html.escape(ach_id)}' "
        f"data-name='{_html.escape(name)}' "
        f"data-tag='{_html.escape(ach_type)}' "
        f"data-aid='{_html.escape(ach_id)}' "
        f"data-cond=\"{cond_safe}\" "
        f"data-cond-text=\"{cond_text_safe}\" "
        f"data-desc=\"{desc_safe}\" "
        f"data-img='{_html.escape(card_badge_url)}' "
        f"data-locked='{locked_flag}' "
        f"data-card-theme='{card_theme_safe}' "
        f"data-card-stars='{card_stars_safe}' "
        f"data-no='{card_no_safe}' "
        f"data-story-short='{story_short_safe}' "
        f"onclick='openModal(this)'>"
        f"  <div class='ccg-stage-mount' id='stage-{_html.escape(ach_id)}'></div>"
        f"</div>"
    )


# ─── API: 某日练习明细 ─────────────────────────────────────────────────────
# ─── API: 月份数据 (feat/month-chart) - 必须注册在 /api/practices/{date_str} 之前避免路由抢占
@app.get("/api/practices/monthly")
def api_practices_monthly(month: str):
    """返回指定自然月 (YYYY-MM) 的练习数据. 与 stage chart 同结构, 前端复用 SVG 渲染."""
    try:
        parts = month.split("-")
        view_year = int(parts[0])
        view_month = int(parts[1])
        if not (1 <= view_month <= 12) or view_year < 2000:
            raise ValueError
    except (IndexError, ValueError):
        return JSONResponse({"error": "month 格式必须是 YYYY-MM"}, status_code=400)

    today = dt.date.today()
    if (view_year, view_month) > (today.year, today.month):
        view_year, view_month = today.year, today.month

    month_start = dt.date(view_year, view_month, 1)
    if view_month == 12:
        month_end = dt.date(view_year + 1, 1, 1) - dt.timedelta(days=1)
    else:
        month_end = dt.date(view_year, view_month + 1, 1) - dt.timedelta(days=1)

    # 当前月截止今天, 历史月画完整
    if view_year == today.year and view_month == today.month:
        end_date = today
    else:
        end_date = month_end

    dates_in_month = []
    cur = month_start
    while cur <= end_date:
        dates_in_month.append(cur.isoformat())
        cur += dt.timedelta(days=1)

    # P0-2026-08-06: MySQL 后端没有 _conn 属性, 用 _get_connection; ? 占位符走 db_adapter
    from src import db_adapter
    c = db_adapter.execute(db._get_connection(),
        "SELECT date, items FROM daily_practices WHERE date BETWEEN ? AND ?",
        (month_start.isoformat(), end_date.isoformat()))
    rows = c.fetchall()
    practices = {}
    for r in rows:
        # P0-2026-08-06: MySQL date 返 datetime → str key 对齐 dates_in_month
        d_key = r[0].strftime('%Y-%m-%d') if hasattr(r[0], 'strftime') else str(r[0])[:10]
        practices[d_key] = {"items": json.loads(r[1])}

    all_item_ids = set()
    for p in practices.values():
        for it in p.get("items", []):
            all_item_ids.add(it.get("item_id"))
    all_item_ids = sorted(all_item_ids)
    if not all_item_ids:
        return JSONResponse({
            "month": f"{view_year}-{view_month:02d}",
            "month_start": month_start.isoformat(),
            "month_end": month_end.isoformat(),
            "end_date": end_date.isoformat(),
            "dates": dates_in_month,
            "items": [],
            "data": {},
            "seconds_data": {},
            "day_seconds": {},
        })

    item_names = {}
    for iid in all_item_ids:
        nm_c = db_adapter.execute(db._get_connection(),
            "SELECT name FROM practice_items WHERE item_id = ?", (iid,))
        nm = nm_c.fetchone()
        item_names[iid] = nm[0] if nm else f"科目{iid}"

    data = {}
    seconds_data = {}
    day_seconds = {}
    for d in dates_in_month:
        data[d] = {}
        seconds_data[d] = {}
        p = practices.get(d, {"items": []})
        item_map = {}
        sec_map = {}
        for it in p.get("items", []) or []:
            iid = it.get("item_id")
            item_map[iid] = it.get("minutes", 0)
            sec_map[iid] = pick_seconds(it.get("seconds"), it.get("minutes"))
        day_total = 0
        for iid in all_item_ids:
            # data 仍是分钟数（图表柱高）。秒走平行的 seconds_data，不把格子改成对象。
            data[d][iid] = item_map.get(iid, None)
            if iid in sec_map:
                seconds_data[d][iid] = sec_map[iid]
                day_total += sec_map[iid]
            else:
                seconds_data[d][iid] = None
        day_seconds[d] = day_total

    return JSONResponse({
        "month": f"{view_year}-{view_month:02d}",
        "month_start": month_start.isoformat(),
        "month_end": month_end.isoformat(),
        "end_date": end_date.isoformat(),
        "dates": dates_in_month,
        "items": [{"id": iid, "name": item_names[iid]} for iid in all_item_ids],
        "data": data,
        "seconds_data": seconds_data,
        "day_seconds": day_seconds,
    })


# ─── API: stage 列表 + stage 维 session 明细 (feat/stage-session-print) ─────
# 必须注册在 /api/practices/{date_str} 之前, 避免 "stages"/"stage-detail" 被当日期

def _add_reps(bucket: dict, value) -> None:
    """累计遍数. 全是 NULL 时保持 None, 不要变成 0."""
    if value is None:
        bucket.setdefault("reps", None)
        return
    if bucket.get("reps") is None:
        bucket["reps"] = int(value)
    else:
        bucket["reps"] = int(bucket["reps"]) + int(value)


def _iso_date_field(v) -> Optional[str]:
    """date/str/None → ISO 字符串 (JSON 安全)."""
    if v is None or v == "":
        return None
    if isinstance(v, dt.date) and not isinstance(v, dt.datetime):
        return v.isoformat()
    if isinstance(v, dt.datetime):
        return v.date().isoformat()
    return str(v)[:10]


def _build_stage_detail_payload(stage: dict) -> dict:
    """把 assignment row + sessions 聚合成打印页 payload."""
    stage_start = _iso_date_field(stage.get("stage_start"))
    stage_end = _iso_date_field(stage.get("stage_end"))
    if not stage_start:
        return {"error": "stage 缺少 stage_start"}
    today_s = dt.date.today().isoformat()
    effective_end = stage_end or today_s
    # 进行中 stage: 明细截止今天; 历史 stage: 用 stage_end
    end_for_sessions = min(effective_end, today_s) if stage_end is None or stage_end >= today_s else effective_end

    start_d = dt.date.fromisoformat(stage_start)
    end_d = dt.date.fromisoformat(end_for_sessions)
    sessions = db.get_practice_sessions_in_range(start_d, end_d)

    # by_item 聚合
    by_item_map = {}  # item_id -> {item_name, minutes, session_count}
    for s in sessions:
        iid = s.get("item_id")
        if iid is None:
            continue
        if iid not in by_item_map:
            by_item_map[iid] = {
                "item_id": iid,
                "item_name": s.get("item_name") or "未知科目",
                "minutes": 0,
                "seconds": 0,
                "session_count": 0,
                "reps": None,
            }
        by_item_map[iid]["minutes"] += int(s.get("duration_minutes") or 0)
        by_item_map[iid]["seconds"] += pick_seconds(s.get("duration_seconds"), s.get("duration_minutes"))
        by_item_map[iid]["session_count"] += 1
        _add_reps(by_item_map[iid], s.get("reps"))
        if s.get("item_name"):
            by_item_map[iid]["item_name"] = s["item_name"]

    by_item = sorted(by_item_map.values(), key=lambda x: (-x["minutes"], x["item_id"]))
    total_minutes = sum(x["minutes"] for x in by_item)
    total_seconds = sum(x["seconds"] for x in by_item)
    practice_dates = sorted({s.get("practice_date") for s in sessions if s.get("practice_date")})

    # days: 按日 → 科目 → session (dad 拍板 A)
    days_map = {}  # date -> {item_id -> {meta, sessions[]}}
    item_order_in_day = {}
    for s in sessions:
        d = s.get("practice_date")
        if not d:
            continue
        if isinstance(d, dt.date):
            d = d.isoformat()
        else:
            d = str(d)[:10]
        iid = s.get("item_id")
        if d not in days_map:
            days_map[d] = {}
            item_order_in_day[d] = []
        if iid not in days_map[d]:
            days_map[d][iid] = {
                "item_id": iid,
                "item_name": s.get("item_name") or "未知科目",
                "minutes": 0,
                "seconds": 0,
                "sessions": [],
            }
            item_order_in_day[d].append(iid)
        row_seconds = pick_seconds(s.get("duration_seconds"), s.get("duration_minutes"))
        row = {
            "id": s.get("id"),
            "started_at": s.get("started_at"),
            "duration_minutes": int(s.get("duration_minutes") or 0),
            "duration_seconds": row_seconds,
            "tempo_note": s.get("tempo_note") or "",
            "tempo_bpm": s.get("tempo_bpm") or 0,
            "content": s.get("content") or "",
            "content_source": s.get("content_source") or "",
            "is_extra": bool(s.get("is_extra")),
            "reps": s.get("reps"),
        }
        days_map[d][iid]["sessions"].append(row)
        days_map[d][iid]["minutes"] += row["duration_minutes"]
        days_map[d][iid]["seconds"] += row_seconds
        if s.get("item_name"):
            days_map[d][iid]["item_name"] = s["item_name"]

    days = []
    for d in sorted(days_map.keys()):
        groups = []
        day_total = 0
        day_total_seconds = 0
        sess_n = 0
        for iid in item_order_in_day[d]:
            g = days_map[d][iid]
            groups.append(g)
            day_total += g["minutes"]
            day_total_seconds += g["seconds"]
            sess_n += len(g["sessions"])
        days.append({
            "date": d,
            "total_minutes": day_total,
            "total_seconds": day_total_seconds,
            "session_count": sess_n,
            "groups": groups,
        })

    # assignment 老师要求全文 (单独卡片)
    assign_items = []
    for it in (stage.get("items") or []):
        assign_items.append({
            "item_id": it.get("item_id"),
            "item": it.get("item") or it.get("item_name") or "未知",
            "metronome": it.get("metronome") or "",
            "requirements": it.get("requirements") or it.get("requirement") or "",
        })

    return {
        "ok": True,
        "stage_order": stage.get("stage_order"),
        "lesson_date": _iso_date_field(stage.get("lesson_date")),
        "stage_start": stage_start,
        "stage_end": stage_end,
        "effective_end": end_for_sessions,
        "notes": stage.get("notes") or "",
        "summary": {
            "total_minutes": total_minutes,
            "total_seconds": total_seconds,
            "practice_days": len(practice_dates),
            "session_count": len(sessions),
            "item_count": len(by_item),
        },
        "assignment_items": assign_items,
        "by_item": by_item,
        "days": days,
    }


def _safe_iso_date(v) -> Optional[str]:
    s = _iso_date_field(v)
    if not s:
        return None
    try:
        dt.date.fromisoformat(s)
    except Exception:
        return None
    return s


def _stage_order_num(v) -> float:
    try:
        return float(v)
    except Exception:
        return 0.0


def _aggregate_stage_rows(stages: List[dict], daily_rows: List[dict], today: dt.date) -> List[dict]:
    """给 list_stages() 结果补齐练习聚合字段，并修正负序早期大课窗口/排序。"""
    by_day: Dict[str, List[dict]] = {}
    for row in daily_rows or []:
        day = str(row.get("practice_date") or "")[:10]
        if not day:
            continue
        by_day.setdefault(day, []).append(row)

    def _window_agg(win_start: Optional[str], win_end: Optional[str]) -> Dict[str, object]:
        start_s = _safe_iso_date(win_start)
        end_s = _safe_iso_date(win_end)
        if not start_s or not end_s or end_s < start_s:
            return {
                "practice_days": 0,
                "total_seconds": 0,
                "total_minutes": 0,
                "session_count": 0,
                "practiced_item_count": 0,
                "top_items": [],
            }
        day_set = set()
        total_seconds = 0
        total_minutes = 0
        session_count = 0
        item_totals: Dict[str, int] = {}  # name -> seconds
        for day, rows in by_day.items():
            if day < start_s or day > end_s:
                continue
            day_set.add(day)
            for r in rows:
                sec = int(r.get("total_seconds") or 0)
                mins = int(r.get("total_minutes") or 0)
                cnt = int(r.get("session_count") or 0)
                name = str(r.get("item_name") or "").strip() or f"科目#{r.get('item_id')}"
                total_seconds += sec
                total_minutes += mins
                session_count += cnt
                item_totals[name] = item_totals.get(name, 0) + sec
        top_items = [name for name, _sec in sorted(item_totals.items(), key=lambda kv: (-kv[1], kv[0]))[:3]]
        return {
            "practice_days": len(day_set),
            "total_seconds": total_seconds,
            "total_minutes": total_minutes,
            "session_count": session_count,
            "practiced_item_count": len(item_totals),
            "top_items": top_items,
        }

    pos = [s for s in stages if _stage_order_num(s.get("stage_order")) > 0]
    legacy = [s for s in stages if _stage_order_num(s.get("stage_order")) < 0]

    # 正序：保持 list_stages() 的 DESC（通常已是按 stage_order DESC, id DESC）
    pos.sort(key=lambda s: (_stage_order_num(s.get("stage_order")), int(s.get("id") or 0)), reverse=True)

    # 负序：先按 lesson_date ASC 推算非重叠窗口，再反转为 lesson_date DESC 输出
    legacy.sort(key=lambda s: (_safe_iso_date(s.get("lesson_date")) or "9999-12-31", int(s.get("id") or 0)))

    today_s = today.isoformat()
    out: List[dict] = []

    for s in pos:
        start_s = _safe_iso_date(s.get("stage_start"))
        raw_end = _safe_iso_date(s.get("stage_end"))
        end_s = raw_end or today_s
        if end_s > today_s:
            end_s = today_s
        agg = _window_agg(start_s, end_s)
        top_items = agg["top_items"] or list(s.get("assigned_items") or [])[:3]
        out.append({
            "id": s["id"],
            "stage_order": s.get("stage_order"),
            "lesson_date": _iso_date_field(s.get("lesson_date")),
            "stage_start": _iso_date_field(s.get("stage_start")),
            "stage_end": _iso_date_field(s.get("stage_end")),
            "item_count": s.get("item_count") or 0,
            "assigned_items": list(s.get("assigned_items") or []),
            "practice_days": agg["practice_days"],
            "total_seconds": agg["total_seconds"],
            "total_minutes": agg["total_minutes"],
            "session_count": agg["session_count"],
            "practiced_item_count": agg["practiced_item_count"],
            "top_items": top_items,
            "is_legacy": False,
            "is_current": bool(start_s and start_s <= today_s and (raw_end is None or raw_end >= today_s)),
        })

    legacy_out: List[dict] = []
    legacy_cap = "2026-03-14"
    for i, s in enumerate(legacy):
        start_s = _safe_iso_date(s.get("stage_start"))
        # 下一期 lesson_date 前一天
        if i + 1 < len(legacy):
            next_lesson = _safe_iso_date(legacy[i + 1].get("lesson_date"))
            if next_lesson:
                try:
                    win_end = (dt.date.fromisoformat(next_lesson) - dt.timedelta(days=1)).isoformat()
                except Exception:
                    win_end = legacy_cap
            else:
                win_end = legacy_cap
        else:
            raw_end = _safe_iso_date(s.get("stage_end")) or legacy_cap
            win_end = raw_end if raw_end <= legacy_cap else legacy_cap
        if start_s and win_end < start_s:
            win_end = start_s
        agg = _window_agg(start_s, win_end)
        top_items = agg["top_items"] or list(s.get("assigned_items") or [])[:3]
        legacy_out.append({
            "id": s["id"],
            "stage_order": s.get("stage_order"),
            "lesson_date": _iso_date_field(s.get("lesson_date")),
            "stage_start": _iso_date_field(s.get("stage_start")),
            "stage_end": None,  # 负序阶段隐藏重叠 end，前端按 is_legacy 展示
            "item_count": s.get("item_count") or 0,
            "assigned_items": list(s.get("assigned_items") or []),
            "practice_days": agg["practice_days"],
            "total_seconds": agg["total_seconds"],
            "total_minutes": agg["total_minutes"],
            "session_count": agg["session_count"],
            "practiced_item_count": agg["practiced_item_count"],
            "top_items": top_items,
            "is_legacy": True,
            "is_current": False,
            "_lesson_date_sort": _safe_iso_date(s.get("lesson_date")) or "",
        })

    # 负序输出：lesson_date DESC（最新 #12 在前）
    legacy_out.sort(key=lambda x: (x.get("_lesson_date_sort") or "", int(x.get("id") or 0)), reverse=True)
    for x in legacy_out:
        x.pop("_lesson_date_sort", None)

    # is_current 兜底：若没有任何正序阶段覆盖今天，则把最新正序阶段标记为 current
    if pos and not any(x.get("is_current") for x in out):
        out[0]["is_current"] = True

    return out + legacy_out


@app.get("/api/practices/stages")
def api_practices_stages():
    """历史 stage 列表 (打印页切换器用). 字段全字符串/基础类型, JSON 安全."""
    stages = db.list_stages()
    try:
        daily_rows = db.get_daily_item_practice_summary()
    except Exception:
        # 兜底：聚合失败不阻断旧字段（保持向后兼容）
        daily_rows = []
    out = _aggregate_stage_rows(stages, daily_rows, dt.date.today())
    return JSONResponse({"ok": True, "count": len(out), "stages": out})


@app.get("/api/practices/stage-detail")
def api_practices_stage_detail(
    date: Optional[str] = None,
    stage_order: Optional[float] = None,
):
    """Stage 维 session 明细 (按日→科目→session). 打印页数据源.

    查询优先级: stage_order > date(所属 stage) > 今天所属 stage.
    """
    stage = None
    if stage_order is not None:
        # Sprint 26081001: stage_order 可能是浮点 (0.01-0.12 早期大课), 不再 int() 强制转
        stage = db.get_stage_by_order(stage_order)
        if not stage:
            return JSONResponse({"ok": False, "error": f"找不到 Stage {stage_order}"}, status_code=404)
    else:
        day_s = date
        if not day_s:
            day_s = dt.date.today().isoformat()
        try:
            day = dt.date.fromisoformat(day_s)
        except ValueError:
            return JSONResponse({"ok": False, "error": "date 格式必须 YYYY-MM-DD"}, status_code=400)
        stage = db.get_stage_containing_date(day)
        if not stage:
            return JSONResponse({"ok": False, "error": f"{day_s} 不在任何 stage 中"}, status_code=404)

    payload = _build_stage_detail_payload(stage)
    if payload.get("error"):
        return JSONResponse({"ok": False, "error": payload["error"]}, status_code=400)
    return JSONResponse(payload)


# ─── API: stage 维 report 图片 (sprint-26080103) ──────────────────────────────
# 走 hermes chat + FAL GPT Image 2, 跟月报 /api/practice-report/generate 同模式
# 落盘到 data/reports/stage-{order}-{timestamp}.png, 写 report_artifacts 表 (新表)


def _resolve_stage(stage_order: Optional[float], date: Optional[str]) -> Optional[dict]:
    """复用 api_practices_stage_detail 内部 stage 查询逻辑 (提取为共用 helper)."""
    if stage_order is not None:
        # Sprint 26081001: stage_order 可能是浮点 (0.01-0.12 早期大课), 不再 int() 强制转
        return db.get_stage_by_order(stage_order)
    day_s = date
    if not day_s:
        day_s = dt.date.today().isoformat()
    try:
        day = dt.date.fromisoformat(day_s)
    except ValueError:
        return None
    return db.get_stage_containing_date(day)


def _filter_payload_by_days(payload: dict, days_csv: Optional[str]) -> dict:
    """按 days CSV (逗号分隔 YYYY-MM-DD) 过滤 payload.days, 重算 summary / by_item."""
    if not days_csv:
        return payload
    keep = {d.strip() for d in days_csv.split(",") if d.strip()}
    if not keep:
        return payload
    days = [d for d in (payload.get("days") or []) if d.get("date") in keep]
    total = sum(int(d.get("total_minutes") or 0) for d in days)
    total_seconds = sum(pick_seconds(d.get("total_seconds"), d.get("total_minutes")) for d in days)
    sess_n = sum(int(d.get("session_count") or 0) for d in days)
    item_map: dict = {}
    for d in days:
        for g in d.get("groups") or []:
            gid = g.get("item_id")
            if gid is None:
                continue
            if gid not in item_map:
                item_map[gid] = {
                    "item_id": gid,
                    "item_name": g.get("item_name") or "未知科目",
                    "minutes": 0,
                    "seconds": 0,
                    "session_count": 0,
                    "reps": None,
                }
            item_map[gid]["minutes"] += int(g.get("minutes") or 0)
            item_map[gid]["seconds"] += pick_seconds(g.get("seconds"), g.get("minutes"))
            item_map[gid]["session_count"] += len(g.get("sessions") or [])
            for sess in g.get("sessions") or []:
                _add_reps(item_map[gid], sess.get("reps") if isinstance(sess, dict) else None)
            if g.get("item_name"):
                item_map[gid]["item_name"] = g["item_name"]
    by_item = sorted(item_map.values(), key=lambda x: (-x["minutes"], x["item_id"]))
    payload["days"] = days
    payload["by_item"] = by_item
    payload["summary"] = {
        "total_minutes": total,
        "total_seconds": total_seconds,
        "practice_days": len(days),
        "session_count": sess_n,
        "item_count": len(by_item),
    }
    return payload


@app.post("/api/practices/stage-image")
async def api_practices_stage_image(
    stage_order: Optional[float] = None,
    date: Optional[str] = None,
    days: Optional[str] = None,
):
    """生成 stage 维 report 图片 (SSE 流式状态).

    复用 _build_stage_detail_payload 的数据, 走 hermes + FAL GPT Image 2.
    days: 可选, "2026-07-01,2026-07-02,..." 过滤; 不传=全 stage 日子.
    落盘: data/reports/stage-{order}-{timestamp}.png
    写表: report_artifacts (kind='stage_image', ref_id=stage_order)
    """
    from src.report_templates import build_stage_image_prompt
    from src.database import db as _db  # noqa: F401  # 用 _db._get_connection() 写表

    stage = _resolve_stage(stage_order, date)
    if not stage:
        return JSONResponse(
            {"ok": False, "error": "找不到 stage (stage_order/date 都不在已有 stage 范围内)"},
            status_code=404,
        )
    payload = _build_stage_detail_payload(stage)
    if payload.get("error"):
        return JSONResponse({"ok": False, "error": payload["error"]}, status_code=400)
    payload = _filter_payload_by_days(payload, days)

    project_root = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))

    from fastapi.responses import StreamingResponse
    import json as _json
    import threading
    import queue as _q
    from datetime import datetime as _dt

    def _generate_stream():
        result_queue: "_q.Queue" = _q.Queue()

        def run_generation():
            try:
                result_queue.put(("status", "构建 prompt..."))
                prompt, aspect_ratio = build_stage_image_prompt(payload, child_name())
                result_queue.put(("status", f"Prompt 已构建（{len(prompt)} 字符）· {aspect_ratio}"))

                import subprocess
                import tempfile
                result_queue.put(("status", "正在调用 hermes + FAL gpt-image-2 生成图片，约需 30-60 秒..."))
                query = f"用 image_generate 工具生成图片，prompt 如下，aspect_ratio 用 {aspect_ratio}：\n\n{prompt}"
                with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
                    f.write(query)
                    tmp_path = f.name
                shell_cmd = f'hermes chat -q "$(cat {tmp_path})" -t image_gen --yolo -Q'
                proc = subprocess.Popen(
                    shell_cmd, shell=True,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    cwd=project_root, bufsize=1, text=True,
                )
                output_lines = []
                stdout = proc.stdout
                if stdout is not None:
                    for line in stdout:
                        line = line.rstrip()
                        output_lines.append(line)
                        result_queue.put(("output", line))
                proc.wait(timeout=120)
                output = "\n".join(output_lines)
                result_queue.put(("status", f"hermes 进程结束 (exit={proc.returncode})"))
                try:
                    os.unlink(tmp_path)
                except Exception:
                    pass

                # sprint-26080103 v2: 用新解析函数 (支持 markdown URL: 格式 + 4 种 pattern)
                from src.kid_app.utils.image_extractor import extract_image_source
                image_source = extract_image_source(output)
                if not image_source:
                    result_queue.put(("error", f"未找到图片。hermes 输出:\n{output[:500]}"))
                    return

                result_queue.put(("status", "图片已获取，正在保存..."))
                report_dir = os.path.join(project_root, "data", "reports")
                os.makedirs(report_dir, exist_ok=True)
                ts = _dt.now().strftime("%Y%m%d-%H%M")
                order = payload.get("stage_order")
                filename = f"stage-{order}-{ts}.png"
                dest_path = os.path.join(report_dir, filename)

                # sprint-26080103 v2.1: 改用 urlopen + retry + ssl context, 解决 SSL EOF + timeout
                # 老代码 urlretrieve 缺 retry + 缺 timeout, FAL CDN 偶发 UNEXPECTED_EOF
                if image_source.startswith("http"):
                    from src.kid_app.utils.image_extractor import _download_image_with_retry
                    try:
                        _download_image_with_retry(image_source, dest_path, result_queue=result_queue)
                    except Exception as dl_err:
                        result_queue.put(("error", f"下载 CDN 图片失败: {dl_err}"))
                        return
                else:
                    import shutil
                    shutil.copy2(image_source, dest_path)

                result_queue.put(("status", "图片已保存，正在记录到数据库..."))
                with _db._get_connection() as conn:
                    cur = conn.cursor()
                    # P0-2026-08-06: SQLite 走 INTEGER PRIMARY KEY AUTOINCREMENT + created_at TEXT,
                    # MySQL 走 BIGINT PRIMARY KEY AUTO_INCREMENT + created_at DATETIME.
                    # 整个 DDL 分支避免 SQLite 不认 BIGINT AUTOINCREMENT 报错.
                    if db_adapter.is_mysql_env():
                        _ddl = (
                            "CREATE TABLE IF NOT EXISTS report_artifacts ("
                            " id BIGINT PRIMARY KEY AUTO_INCREMENT,"
                            " kind TEXT NOT NULL,"
                            " ref_id TEXT,"
                            " prompt TEXT,"
                            " image_path TEXT NOT NULL,"
                            " created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP"
                            ")"
                        )
                    else:
                        _ddl = (
                            "CREATE TABLE IF NOT EXISTS report_artifacts ("
                            " id INTEGER PRIMARY KEY AUTOINCREMENT,"
                            " kind TEXT NOT NULL,"
                            " ref_id TEXT,"
                            " prompt TEXT,"
                            " image_path TEXT NOT NULL,"
                            " created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP"
                            ")"
                        )
                    cur.execute(_ddl)
                    cur = db_adapter.execute(conn,
                        "INSERT INTO report_artifacts (kind, ref_id, prompt, image_path) VALUES (?, ?, ?, ?)",
                        ("stage_image", str(order) if order is not None else None, prompt, dest_path),
                    )
                    artifact_id = cur.lastrowid
                    conn.commit()

                result_queue.put(("done", {
                    "ok": True,
                    "report_id": artifact_id,
                    "image_path": dest_path,
                    "image_url": f"/api/practices/stage-image/file/{artifact_id}",
                    "stage_order": order,
                }))
            except Exception as e:
                result_queue.put(("error", str(e)))

        thread = threading.Thread(target=run_generation, daemon=True)
        thread.start()

        while True:
            try:
                msg_type, msg_data = result_queue.get(timeout=125)
            except _q.Empty:
                yield f"data: {_json.dumps({'type': 'error', 'message': '生成超时（125秒）'})}\n\n"
                break
            if msg_type == "status":
                yield f"data: {_json.dumps({'type': 'status', 'message': msg_data})}\n\n"
            elif msg_type == "output":
                yield f"data: {_json.dumps({'type': 'output', 'message': msg_data})}\n\n"
            elif msg_type == "error":
                yield f"data: {_json.dumps({'type': 'error', 'message': msg_data})}\n\n"
                break
            elif msg_type == "done":
                yield f"data: {_json.dumps({'type': 'done', 'data': msg_data})}\n\n"
                break

        thread.join(timeout=5)

    return StreamingResponse(
        _generate_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/practices/stage-image/file/{artifact_id}")
def api_stage_image_file(artifact_id: int):
    """返回 stage 维 report 图片文件 (跟月报 /api/practice-report/image/{id} 同款)."""
    from src.database import db as _db
    from fastapi.responses import FileResponse
    with _db._get_connection() as conn:
        cur = conn.cursor()
        cur = db_adapter.execute(conn, "SELECT image_path FROM report_artifacts WHERE id=?", (artifact_id,))
        row = cur.fetchone()
    if not row:
        return JSONResponse({"ok": False, "error": "report not found"}, status_code=404)
    image_path = row["image_path"] if isinstance(row, dict) else row[0]
    if not image_path or not os.path.exists(image_path):
        return JSONResponse({"ok": False, "error": "image file missing"}, status_code=404)
    return FileResponse(image_path, media_type="image/png")


@app.get("/api/practices/stage-image/history")
def api_stage_image_history(limit: int = 20):
    """查最近 N 个 stage 维 report artifact."""
    from src.database import db as _db
    with _db._get_connection() as conn:
        cur = conn.cursor()
        # sprint-26080103: 同 POST handler, history 也建表 (老 db 没这表就建)
        # P0-2026-08-06: SQLite / MySQL DDL 走两套 (关键字 AUTOINCREMENT vs AUTO_INCREMENT + INTEGER vs BIGINT)
        if db_adapter.is_mysql_env():
            _ddl = (
                "CREATE TABLE IF NOT EXISTS report_artifacts ("
                " id BIGINT PRIMARY KEY AUTO_INCREMENT,"
                " kind TEXT NOT NULL,"
                " ref_id TEXT,"
                " prompt TEXT,"
                " image_path TEXT NOT NULL,"
                " created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP"
                ")"
            )
        else:
            _ddl = (
                "CREATE TABLE IF NOT EXISTS report_artifacts ("
                " id INTEGER PRIMARY KEY AUTOINCREMENT,"
                " kind TEXT NOT NULL,"
                " ref_id TEXT,"
                " prompt TEXT,"
                " image_path TEXT NOT NULL,"
                " created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP"
                ")"
            )
        cur.execute(_ddl)
        conn.commit()
        cur = db_adapter.execute(conn,
            "SELECT id, kind, ref_id, image_path, created_at FROM report_artifacts "
            "WHERE kind='stage_image' ORDER BY id DESC LIMIT ?",
            (limit,))
        rows = cur.fetchall()
    out = []
    for r in rows:
        out.append({
            "id": r["id"] if isinstance(r, dict) else r[0],
            "kind": r["kind"] if isinstance(r, dict) else r[1],
            "stage_order": r["ref_id"] if isinstance(r, dict) else r[2],
            "image_path": r["image_path"] if isinstance(r, dict) else r[3],
            "image_url": f"/api/practices/stage-image/file/{r['id'] if isinstance(r, dict) else r[0]}",
            "created_at": r["created_at"] if isinstance(r, dict) else r[4],
        })
    return JSONResponse({"ok": True, "artifacts": out})


def _practice_date10(column: str) -> str:
    """日期列统一成 YYYY-MM-DD。SQLite 存文本，MySQL 的 DATE 会带 00:00:00。"""
    return f"substr(CAST({column} AS CHAR), 1, 10)"


def _session_seconds_sql() -> str:
    """秒是真值。秒为 0 但分钟 > 0 是没回填的旧行，退回分钟 × 60。"""
    return (
        "CASE WHEN duration_seconds IS NULL "
        "OR (duration_seconds = 0 AND COALESCE(duration_minutes, 0) > 0) "
        "THEN COALESCE(duration_minutes, 0) * 60 "
        "ELSE COALESCE(duration_seconds, 0) END"
    )


def _parse_year_month(month: Optional[str]) -> Optional[Tuple[int, int]]:
    if not month:
        today = dt.date.today()
        return today.year, today.month
    parts = month.split("-")
    if len(parts) != 2 or len(parts[0]) != 4 or len(parts[1]) != 2:
        return None
    try:
        year = int(parts[0])
        mon = int(parts[1])
    except ValueError:
        return None
    if year < 2000 or not (1 <= mon <= 12):
        return None
    return year, mon


@app.get("/api/practices/overview")
def api_practices_overview():
    """票夹顶上的两个总数字：累计有练习的天数、当前连续天数。

    连续天数直接复用 streak_days()（从昨天往前数，今天没练不计断）。
    累计天数数 daily_practices 里 total_minutes > 0 的日子，和连续天数同一张表。
    """
    from src import db_adapter

    date10 = _practice_date10("date")
    cur = db_adapter.execute(
        db._get_connection(),
        f"SELECT COUNT(*), MAX({date10}) FROM daily_practices "
        "WHERE COALESCE(total_minutes, 0) > 0",
    )
    row = cur.fetchone()
    practice_days = int(row[0] or 0) if row else 0
    last_date = str(row[1])[:10] if row and row[1] else ""
    return JSONResponse({
        "streak": streak_days(),
        "practice_days": practice_days,
        "last_date": last_date,
    })


@app.get("/api/practices/item-stats")
def api_practice_item_stats(item_id: Optional[str] = None, month: Optional[str] = None):
    """一个科目的全部历史，外加某自然月的练习日期（票夹点阵）。

    只读。不写库。dizical-minip 不调用，旧端点的字段不变。
    """
    from src import db_adapter

    if item_id is None or not str(item_id).strip().lstrip("-").isdigit():
        return JSONResponse({"error": "item_id 必须是整数"}, status_code=400)
    iid = int(item_id)
    parsed = _parse_year_month(month)
    if parsed is None:
        return JSONResponse({"error": "month 格式必须是 YYYY-MM"}, status_code=400)
    year, mon = parsed
    month_start = dt.date(year, mon, 1)
    if mon == 12:
        month_end = dt.date(year + 1, 1, 1) - dt.timedelta(days=1)
    else:
        month_end = dt.date(year, mon + 1, 1) - dt.timedelta(days=1)

    date10 = _practice_date10("practice_date")
    secs = _session_seconds_sql()
    conn = db._get_connection()
    cur = db_adapter.execute(
        conn,
        f"""
        SELECT COUNT(*),
               COUNT(DISTINCT {date10}),
               COALESCE(SUM({secs}), 0),
               COALESCE(MAX({secs}), 0),
               MAX({date10}),
               MAX(item_name)
        FROM practice_sessions
        WHERE item_id = ?
        """,
        (iid,),
    )
    row = cur.fetchone()
    sessions = int(row[0] or 0) if row else 0
    days = int(row[1] or 0) if row else 0
    total_seconds = int(row[2] or 0) if row else 0
    max_seconds = int(row[3] or 0) if row else 0
    last_raw = row[4] if row else None
    name = row[5] if row and row[5] else ""
    last_date = str(last_raw)[:10] if last_raw else ""
    if last_date:
        days_ago = (dt.date.today() - dt.date.fromisoformat(last_date)).days
    else:
        days_ago = None
    minutes = (total_seconds + 59) // 60 if total_seconds > 0 else 0
    max_minutes = (max_seconds + 59) // 60 if max_seconds > 0 else 0

    cur = db_adapter.execute(
        conn,
        f"""
        SELECT DISTINCT {date10} AS d
        FROM practice_sessions
        WHERE item_id = ?
          AND {date10} >= ?
          AND {date10} <= ?
        ORDER BY d
        """,
        (iid, month_start.isoformat(), month_end.isoformat()),
    )
    practice_dates = [str(r[0])[:10] for r in cur.fetchall() if r and r[0]]
    return JSONResponse({
        "item_id": iid,
        "name": name,
        "days": days,
        "sessions": sessions,
        "minutes": minutes,
        "total_seconds": total_seconds,
        "max_minutes": max_minutes,
        "max_seconds": max_seconds,
        "last_date": last_date,
        "days_ago": days_ago,
        "month": f"{year:04d}-{mon:02d}",
        "practice_dates": practice_dates,
    })


@app.get("/api/practices/{date_str}")
def api_practice_day(date_str: str):
    """返回指定日期的练习明细 (兼容旧 items 字段, 2026-07-27 新增 sessions[])"""
    try:
        day = dt.date.fromisoformat(date_str)
    except ValueError:
        return JSONResponse({"error": "无效日期格式"}, status_code=400)
    practice = db.get_daily_practice(day)
    if not practice:
        return JSONResponse({
            "date": date_str, "id": None, "items": [], "total_minutes": 0,
            "total_seconds": 0,
            "log": "", "behavior_log": [], "sessions": [],
        })
    # 2026-07-27: 新增 sessions[] (按时间升序), 老客户端不读这个字段无影响
    sessions = db.get_practice_sessions(day)
    # P0-2026-08-07: MySQL 端 behavior_log 存 JSON 字符串, SQLite 端已是数组 → 统一解析成数组
    beh = practice.get("behavior_log", [])
    if isinstance(beh, str):
        try:
            beh = json.loads(beh) if beh else []
        except (TypeError, ValueError):
            beh = []
    items_out = [annotate_item(it) for it in (practice.get("items") or []) if isinstance(it, dict)]
    sessions_out = [annotate_session(s) for s in (sessions or [])]
    beh_out = [annotate_behavior(e) for e in (beh or []) if isinstance(e, dict)]
    if items_out:
        total_seconds = sum(it["seconds"] for it in items_out)
    else:
        total_seconds = pick_seconds(practice.get("total_seconds"), practice.get("total_minutes", 0))
    return JSONResponse({
        "date": date_str,
        "id": practice.get("id"),
        "items": items_out,
        "total_minutes": practice.get("total_minutes", 0),
        "total_seconds": total_seconds,
        "log": practice.get("log", ""),
        "behavior_log": beh_out,
        "sessions": sessions_out,
    })


# 2026-07-27: 新增 session 专用端点 (PRD: AI-PRD-练习计时细分内容-260727.md)
# ⚠️ 路由顺序: 静态路径 (/latest) 必须在变量路径 (/{date_str}) 之前
# 跟 sibling endpoint param parsing 7-23 教训一致 (PR #165)
@app.get("/api/practice-sessions/latest")
def api_practice_sessions_latest(item_id: int):
    """返回某 item_id 最近一次 session (Q1=B 速度默认值用).

    优先读 practice_items 冗余列 (last_tempo_note/last_tempo_bpm), 走 save 时同步,
    避免每次切科目查整张 sessions 表.
    """
    if not item_id:
        return JSONResponse({"ok": False, "error": "缺少 item_id"}, status_code=400)
    tempo = db.get_latest_session_tempo(int(item_id))
    if not tempo:
        return JSONResponse({
            "ok": True,
            "found": False,
            "item_id": item_id,
            "tempo_note": None,
            "tempo_bpm": None,
        })
    return JSONResponse({
        "ok": True,
        "found": True,
        "item_id": item_id,
        "tempo_note": tempo["last_tempo_note"],
        "tempo_bpm": tempo["last_tempo_bpm"],
        "last_session_at": tempo.get("last_session_at"),
    })


@app.get("/api/practice-sessions/{date_str}")
def api_practice_sessions(date_str: str, item_id: Optional[int] = None):
    """返回某日全部 session, 可选 ?item_id= 过滤. 顺序: created_at ASC."""
    try:
        day = dt.date.fromisoformat(date_str)
    except ValueError:
        return JSONResponse({"ok": False, "error": "无效日期格式"}, status_code=400)
    sessions = db.get_practice_sessions(day, item_id=item_id)
    return JSONResponse({
        "ok": True,
        "date": date_str,
        "count": len(sessions),
        "sessions": sessions,
    })


@app.delete("/api/practice-sessions/{session_id}")
async def api_delete_practice_session(session_id: int, request: Request):
    """删单条 session, 重算 daily 汇总, 写 audit.

    Sprint 09 P0-12 (PR-D): 接 If-Match header 乐观锁. 缺 header = 跳过校验 (兼容旧调用),
    存在 header = 服务端校验 current_version == expected, 不匹配返 409.
    """
    try:
        if_match = request.headers.get("if-match")
        expected_version = int(if_match) if if_match is not None else None
        db.delete_practice_session(int(session_id), expected_version=expected_version)
        return JSONResponse({"ok": True, "session_id": session_id})
    except ValueError as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=404)
    except ConflictError as e:
        # Sprint 09 P0-12: 乐观锁冲突 409, body 携带 current_version 供前端刷新.
        return JSONResponse(
            {"ok": False, "error": str(e), "code": "VERSION_CONFLICT",
             "current_version": e.current_version},
            status_code=409,
        )
    except Exception as e:
        import traceback, logging
        logging.error(f"API error: {e}\n{traceback.format_exc()}")
        return JSONResponse({"ok": False, "error": "服务器内部错误"}, status_code=500)


@app.put("/api/practice-sessions/{session_id}")
async def api_update_practice_session(session_id: int, request: Request):
    """更新 session 的 tempo/content/duration (含乐观锁).

    Sprint 09 P0-12 (PR-D): 接 If-Match header 乐观锁. 缺 header = 跳过校验 (兼容旧调用),
    存在 header = 服务端校验, 不匹配返 409 + current_version.
    成功 UPDATE 后 response 含新 version (前端 ETag 用).
    """
    try:
        body = json.loads(await request.body())
        if_match = request.headers.get("if-match")
        expected_version = int(if_match) if if_match is not None else None
        tempo_note = body.get("tempo_note")
        tempo_bpm = body.get("tempo_bpm")
        content = body.get("content")
        duration_minutes = body.get("duration_minutes")
        duration_seconds = body.get("duration_seconds", None)
        has_duration_seconds = "duration_seconds" in body
        apply_reps = "reps" in body
        reps = body.get("reps") if apply_reps else None
        if apply_reps and reps is not None and (
            isinstance(reps, bool) or not isinstance(reps, int) or not (1 <= reps <= 99)
        ):
            return JSONResponse({"ok": False, "error": "reps 必须在 1-99 之间或为空"}, status_code=400)
        if has_duration_seconds and (
            isinstance(duration_seconds, bool) or not isinstance(duration_seconds, int)
            or duration_seconds <= 0 or duration_seconds > 86400
        ):
            return JSONResponse(
                {"ok": False, "error": "duration_seconds 必须是 1-86400 的整数"},
                status_code=400,
            )
        # 带了秒就把分钟写成 ceil(秒/60)，分钟列语义不变。只带分钟时秒由存储层按分钟×60 同步。
        if has_duration_seconds:
            duration_minutes = write_minutes(duration_minutes or 1, int(duration_seconds))
        if not any([
            tempo_note, tempo_bpm is not None, content,
            duration_minutes is not None, has_duration_seconds, apply_reps,
        ]):
            return JSONResponse({"ok": False, "error": "至少传一个字段"}, status_code=400)
        update_kwargs = dict(
            tempo_note=tempo_note, tempo_bpm=tempo_bpm, content=content,
            duration_minutes=duration_minutes, expected_version=expected_version,
            reps=reps, apply_reps=apply_reps,
        )
        if has_duration_seconds:
            update_kwargs["duration_seconds"] = int(duration_seconds)
        updated = invoke(db.update_practice_session, int(session_id), **update_kwargs)
        if isinstance(updated, dict):
            updated = annotate_session(updated)
        return JSONResponse({"ok": True, "session": updated})
    except ConflictError as e:
        return JSONResponse(
            {"ok": False, "error": str(e), "code": "VERSION_CONFLICT",
             "current_version": e.current_version},
            status_code=409,
        )
    except ValueError as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=400)
    except Exception as e:
        import traceback, logging
        logging.error(f"API error: {e}\n{traceback.format_exc()}")
        return JSONResponse({"ok": False, "error": "服务器内部错误"}, status_code=500)


@app.get("/api/assignments/latest")
def api_assignments_latest(item_id: int):
    """返回某 item_id 最近一次 assignment 的 metronome 字段 (Q1=B fallback 用).

    metronome 字段格式: '♩=82' / '♪=85' (跟 weekly_assignments.items[].metronome 保持一致).
    解析失败 → 尝试宽松匹配 (从 '4/4 ♪=80, 2/4 ♪=69-80' 抓任何一个 ♪=N / ♩=N).
    全部失败 → 返回 found=False, 让前端走硬编码 ♪/80 fallback.

    2026-08-01 fix: 改自己倒序遍历 (DB 是升序), 同时返回 requirements 供前端 tooltip.
    """
    import re
    if not item_id:
        return JSONResponse({"ok": False, "error": "缺少 item_id"}, status_code=400)
    target_id = int(item_id)
    assignments = practice_module.query_assignments(weeks=8)
    # 倒序遍历 (DB 返的是升序, 最新在最后)
    for a in reversed(assignments):
        for it in a.get("items", []):
            if it.get("item_id") == target_id:
                metronome = (it.get("metronome") or "").strip()
                # 严格匹配 ♪=N / ♩=N
                m = re.match(r"^([♪♩♬♯])=(\d+)$", metronome)
                # 宽松匹配: 从长串里抓任一 ♪=N / ♩=N
                if not m:
                    m = re.search(r"([♪♩♬♯])=(\d+)", metronome)
                if m:
                    ld = a.get("lesson_date")
                    reqs = it.get("requirements") or it.get("requirement") or ""
                    return JSONResponse({
                        "ok": True,
                        "found": True,
                        "item_id": target_id,
                        "tempo_note": m.group(1),
                        "tempo_bpm": int(m.group(2)),
                        "lesson_date": str(ld) if ld else None,
                        "requirements": reqs,
                        "metronome_raw": metronome,
                    })
    return JSONResponse({
        "ok": True,
        "found": False,
        "item_id": target_id,
        "tempo_note": None,
        "tempo_bpm": None,
    })

@app.get("/api/practices/stage/{date_str}")
def api_practice_stage(date_str: str):
    """返回指定日期所在stage的练习数据，end_date=date_str（截止到点击日期）"""
    try:
        day = dt.date.fromisoformat(date_str)
    except ValueError:
        return JSONResponse({"error": "无效日期格式"}, status_code=400)

    # P0-2026-08-06: MySQL 后端没有 _conn 属性, 用 _get_connection; ? 占位符走 db_adapter
    from src import db_adapter
    c = db_adapter.execute(db._get_connection(),
        """SELECT stage_start, stage_end FROM weekly_assignments
           WHERE ? >= stage_start
             AND (stage_end IS NULL OR ? <= stage_end)""",
        (date_str, date_str))
    row = c.fetchone()
    if not row:
        return JSONResponse({"error": "该日期不在任何stage中"}, status_code=404)

    stage_start, stage_end = row
    # P0-2026-08-06: MySQL 返 datetime → str (统一 YYYY-MM-DD)
    if hasattr(stage_start, 'strftime'):
        stage_start = stage_start.strftime('%Y-%m-%d')
    if stage_end and hasattr(stage_end, 'strftime'):
        stage_end = stage_end.strftime('%Y-%m-%d')
    # 截止日期 = min(date_str, today)，不超过stage_end（stage_end为NULL则用today）
    today_str = dt.date.today().isoformat()
    effective_end = stage_end if stage_end else today_str
    end_date = min(date_str, today_str, effective_end)
    stage_end_actual = min(effective_end, today_str)

    # 生成日期列表：stage_start 到 end_date
    dates_in_stage = []
    cur = stage_start
    while cur <= stage_end_actual:
        cur_str = str(cur)
        if cur_str <= end_date:
            dates_in_stage.append(cur_str)
        cur = (dt.date.fromisoformat(cur) + dt.timedelta(days=1)).isoformat()

    # 收集所有练习数据（只查有数据的）
    practices = {}
    c2 = db_adapter.execute(db._get_connection(),
        "SELECT date, items, total_minutes FROM daily_practices WHERE date BETWEEN ? AND ?",
        (stage_start, end_date))
    rows = c2.fetchall()
    for r in rows:
        # P0-2026-08-06: MySQL date 返 datetime → str key 对齐 dates_in_stage
        d_key = r[0].strftime('%Y-%m-%d') if hasattr(r[0], 'strftime') else str(r[0])[:10]
        practices[d_key] = {"items": json.loads(r[1]), "total_minutes": r[2]}

    # 收集所有出现的科目（按item_id升序）
    all_item_ids = set()
    for p in practices.values():
        for it in p.get("items", []):
            all_item_ids.add(it.get("item_id"))
    all_item_ids = sorted(all_item_ids)
    if not all_item_ids:
        return JSONResponse({
            "dates": dates_in_stage, "items": [], "data": {},
            "seconds_data": {}, "day_seconds": {},
            "stage_start": stage_start, "stage_end": stage_end,
        })

    # 按item_id获取科目名
    item_names = {}
    for iid in all_item_ids:
        nm_c = db_adapter.execute(db._get_connection(),
            "SELECT name FROM practice_items WHERE item_id = ?", (iid,))
        nm = nm_c.fetchone()
        item_names[iid] = nm[0] if nm else f"科目{iid}"

    # 构建每个日期每科目的分钟数矩阵。柱高仍读 data（分钟）。秒走 seconds_data。
    data = {}
    seconds_data = {}
    day_seconds = {}
    for d in dates_in_stage:
        data[d] = {}
        seconds_data[d] = {}
        p = practices.get(d, {"items": []})
        item_map = {}
        sec_map = {}
        for it in p.get("items", []) or []:
            iid = it.get("item_id")
            item_map[iid] = it.get("minutes", 0)
            sec_map[iid] = pick_seconds(it.get("seconds"), it.get("minutes"))
        day_total = 0
        for iid in all_item_ids:
            data[d][iid] = item_map.get(iid, None)
            if iid in sec_map:
                seconds_data[d][iid] = sec_map[iid]
                day_total += sec_map[iid]
            else:
                seconds_data[d][iid] = None
        day_seconds[d] = day_total

    return JSONResponse({
        "stage_start": stage_start,
        "stage_end": stage_end,
        "end_date": end_date,
        "dates": dates_in_stage,
        "items": [{"id": iid, "name": item_names[iid]} for iid in all_item_ids],
        "data": data,
        "seconds_data": seconds_data,
        "day_seconds": day_seconds,
    })


# ─── API: 练习项目列表 ─────────────────────────────────────────────────────
@app.get("/api/items")
def api_items(include_archived: bool = False):
    items = db.get_practice_items(active_only=True, include_archived=include_archived)
    categories = practice_module.get_categories()
    for item in items:
        item["sessions"] = practice_module.parse_practice_sessions(item.get("content_options"))
    return JSONResponse({"items": items, "categories": categories})


@app.get("/api/practice/session-usage")
def api_practice_session_usage(days: int = 180):
    """各科目近 N 天实际练过的 session 频次（练习助手卡面按高频排序用）。

    只读；不碰 content_options 的静态顺序，dizical-minip 不调用。
    """
    window = max(7, min(730, int(days)))
    return JSONResponse({"days": window, "items": practice_module.session_usage_index(window)})


# ─── API: 归档 / 取消归档练习项目 ───────────────────────────────────────────
@app.post("/api/items/{item_id}/archive")
async def api_archive_item(item_id: int):
    db.archive_practice_item(item_id)
    return JSONResponse({"ok": True})


@app.post("/api/items/{item_id}/unarchive")
async def api_unarchive_item(item_id: int):
    db.unarchive_practice_item(item_id)
    return JSONResponse({"ok": True})

def _try_record_practiced_session(
    item_id: int,
    content: str,
    tempo_bpm: Optional[int],
    tempo_note: Optional[str],
) -> None:
    """打卡后非阻塞沉淀新 session 到备选库（默认隐藏），任何异常只记 warning 不阻塞打卡."""
    if not (content or "").strip():
        return
    try:
        from src.practice_session_library import record_practiced_session
        record_practiced_session(
            int(item_id),
            content,
            bpm=tempo_bpm,
            note=tempo_note,
            default_visible=False,
        )
    except Exception as _lib_err:
        import logging as _logging
        _logging.getLogger(__name__).warning("备选库留档失败(不阻塞打卡): %s", _lib_err)


# ─── API: 打卡 ─────────────────────────────────────────────────────────────
@app.post("/api/log")
async def api_log(request: Request):
    """PR-B: 用 PracticeLogRequest Pydantic 校验 + behavior_log dedup.

    双路径:
    - has_session_detail() == True  → save_practice_session_and_daily_summary (事务内写 behavior_log)
    - has_session_detail() == False → save_daily_practice (兼容旧前端, append_behavior_log)
    """
    try:
        req = PracticeLogRequest.model_validate(json.loads(await request.body()))
    except ValidationError as e:
        # Pydantic v2: e.errors() 含 ctx.error (ValueError), json 序列化失败.
        # 用 json(e.json()) 字符串避免 ValueError 落到 ctx.
        return JSONResponse(
            {"ok": False, "error": "请求参数校验失败", "details": json.loads(e.json())},
            status_code=422,
        )

    date = req.date
    item_name = req.item
    item_id = req.item_id
    minutes = req.minutes
    is_extra = req.is_extra
    practice_at = req.practice_at
    has_session_detail = req.has_session_detail()
    tempo_note = req.tempo_note or "♪"
    tempo_bpm = req.tempo_bpm or 80
    content = req.content or ""
    content_source = req.content_source
    behavior_entries = [e.model_dump() for e in req.behavior_log]
    log_note = req.log
    # 没带 seconds → minutes*60。带了秒时，写入的分钟改成 ceil(秒/60)，响应里的 total 仍是这次写入的分钟。
    seconds = resolve_request_seconds(req.seconds, minutes)
    stored_minutes = write_minutes(minutes, req.seconds)
    for entry in behavior_entries:
        if entry.get("seconds") is None:
            # minutes == 0 的条目写 0 秒；**不得**借用 session 级总秒
            # （独立代码评审 P2：会把「进来看一眼没练」记成整段 session 时长）
            em = int(entry.get("minutes") or 0)
            entry["seconds"] = em * 60 if em else 0
        else:
            entry["seconds"] = int(entry["seconds"])

    # 用 str(date) 统一 key 格式 (ISO YYYY-MM-DD)
    date_key = str(date)

    # 去重 key 含秒。10 秒和 50 秒（都可能 ceil 成 1 分钟）不再互相挡。
    dedup_cached = _check_dedup(date_key, int(item_id), int(minutes),
                                  tempo_bpm, content, practice_at, req.reps, seconds)
    if dedup_cached is not None:
        return JSONResponse(dedup_cached)

    try:
        if is_extra:
            # 2026-07-29 fix: 有 session detail 时只走 save_practice_session_and_daily_summary,
            # 避免 save_daily_practice + save_practice_session_and_daily_summary 双重合并 items
            if has_session_detail:
                s = invoke(
                    db.save_practice_session_and_daily_summary,
                    date, item_name, int(item_id), stored_minutes,
                    tempo_note, tempo_bpm, content, content_source,
                    practice_at=practice_at, is_extra=True, reps=req.reps,
                    seconds=seconds,
                )
                _try_record_practiced_session(int(item_id), content, tempo_bpm, tempo_note)
                # PR-B dedup: session 事务已写 behavior_log, 不再外部 append
                resp = {"ok": True, "total": stored_minutes, "seconds": seconds, "session": s}
                _record_dedup(date_key, int(item_id), int(minutes), resp,
                       tempo_bpm, content, practice_at, req.reps, seconds)
                return JSONResponse(resp)
            # 旧路径: 无 session detail, 只走 save_daily_practice
            items = [{"item": item_name, "item_id": item_id, "minutes": stored_minutes,
                      "seconds": seconds, "is_extra": True}]
            db.save_daily_practice(date, items, stored_minutes, '',
                                   channel='kid_app', method='extra',
                                   practice_at=practice_at)
            for entry in behavior_entries:
                db.append_behavior_log(date, entry)
            resp_legacy = {"ok": True, "total": stored_minutes, "seconds": seconds}
            _record_dedup(date_key, int(item_id), int(minutes), resp_legacy,
                       tempo_bpm, content, practice_at, req.reps, seconds)
            return JSONResponse(resp_legacy)

        # 正常打卡路径
        if has_session_detail:
            # 新路径: 写 session + 同步 daily + 写 audit + 更新冗余列 (整事务)
            s = invoke(
                db.save_practice_session_and_daily_summary,
                date, item_name, int(item_id), stored_minutes,
                tempo_note, tempo_bpm, content, content_source,
                practice_at=practice_at, is_extra=False, reps=req.reps,
                seconds=seconds,
            )
            _try_record_practiced_session(int(item_id), content, tempo_bpm, tempo_note)
            # PR-B dedup: session 事务已写 behavior_log, 不再外部 append
            daily = db.get_daily_practice(date)
            resp_normal = {
                "ok": True,
                "total": daily["total_minutes"] if daily else stored_minutes,
                "seconds": seconds,
                "session": s,
            }
            _record_dedup(date_key, int(item_id), int(minutes), resp_normal,
                       tempo_bpm, content, practice_at, req.reps, seconds)
            return JSONResponse(resp_normal)

        # 旧路径: 走 save_daily_practice 兼容逻辑 (不创建空 session, 避免污染 sessions 表)
        # 注意：只传这一条，不要预合并！save_daily_practice 内部会读 DB 合并
        items = [{"item": item_name, "item_id": item_id, "minutes": stored_minutes, "seconds": seconds}]
        total = stored_minutes  # save_daily_practice 会重新计算，这里只作返回值参考
        db.save_daily_practice(date, items, total, log_note,
                               channel='kid_app', method='timer',
                               practice_at=practice_at)

        # 打卡成功后，追加行为日志（仅旧路径，session 路径已在事务内写）
        for entry in behavior_entries:
            db.append_behavior_log(date, entry)

        resp_legacy_normal = {"ok": True, "total": total, "seconds": seconds}
        _record_dedup(date_key, int(item_id), int(minutes), resp_legacy_normal,
                       tempo_bpm, content, practice_at, req.reps, seconds)
        return JSONResponse(resp_legacy_normal)

    except ValueError as e:
        # 后端兜底校验 (防绕过, 但不向用户展示技术细节)
        return JSONResponse({"ok": False, "error": str(e)}, status_code=400)
    except Exception as e:
        import traceback
        import logging
        logging.error(f"API error: {e}\n{traceback.format_exc()}")
        return JSONResponse({"ok": False, "error": "服务器内部错误"}, status_code=500)

# ─── API: 删除单条练习记录 ─────────────────────────────────────────────────
@app.delete("/api/log")
async def api_delete_log(request: Request):
    import traceback
    try:
        body = json.loads(await request.body())
        date_str = body.get("date")
        item_name = body.get("item")
        item_id = int(body.get("id", 0))
        if not date_str:
            return JSONResponse({"ok": False, "error": "缺少参数"}, status_code=400)
        date = dt.date.fromisoformat(date_str)
        if item_id:
            db.remove_daily_practice_record_by_id(date, item_id)
            after = db.get_daily_practice(date)
        elif item_name:
            db.remove_daily_practice_item(date, item_name)
            after = db.get_daily_practice(date)
        else:
            return JSONResponse({"ok": False, "error": "缺少参数"}, status_code=400)
        return JSONResponse({"ok": True, "items": after["items"] if after else [], "total_minutes": after["total_minutes"] if after else 0})
    except Exception as e:
        import traceback
        import logging
        logging.error(f"API error: {e}\n{traceback.format_exc()}")
        return JSONResponse({"ok": False, "error": "服务器内部错误"}, status_code=500)

# ─── API: 更新练习项目排序 ─────────────────────────────────────────────────
@app.put("/api/items/order")
async def api_update_items_order(request: Request):
    body = json.loads(await request.body())
    orders = body.get("orders", [])
    for entry in orders:
        db.update_practice_item_sort_order(entry["item_id"], entry["sort_order"])
    return JSONResponse({"ok": True})

# ─── API: 表扬海报生成 ─────────────────────────────────────────────────────
# 已下线：图片生成需在 Hermes Agent 对话窗口进行，见 /praise 页面
@app.get("/api/subject_mood/{item_id}")
async def api_subject_mood(item_id: int, name: str = ""):
    """流式生成练习心情 SSE。"""
    from fastapi.responses import StreamingResponse
    from src.kid_app.subject_info import generate_mood_stream

    async def event_stream():
        for token in generate_mood_stream(name):
            yield f"data: {json.dumps({'text': token})}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")

@app.get("/api/subject_summary/{item_id}")
async def api_subject_summary(item_id: int, name: str = ""):
    """流式生成完整科目摘要 SSE。"""
    from fastapi.responses import StreamingResponse
    from src.kid_app.subject_info import generate_summary_stream

    async def event_stream():
        for token in generate_summary_stream(name):
            yield f"data: {json.dumps({'text': token})}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")

@app.post("/api/praise")
async def api_praise(request: Request):
    return JSONResponse({
        "ok": False,
        "error": "Praise poster generation has moved to Hermes Agent. Open /praise and click '打开 Hermes Agent'."
    }, status_code=410)

# ─── 页面路由 ───────────────────────────────────────────────────────────────

# Sprint 26081003: 登录 + 改密页 (公开, 不需 cookie)
from fastapi.templating import Jinja2Templates as _JT_login
_TPL_DIR_login = Path(__file__).parent / "templates"
_tpl_login = _JT_login(directory=str(_TPL_DIR_login))


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request, redirect: str = "/"):
    """登录页 (公开). 已登录直接跳 redirect. (Sprint v3.3.1 hotfix: import RedirectResponse)"""
    from fastapi.responses import RedirectResponse
    from src.kid_app.auth import get_current_user
    cur = await get_current_user(request)
    target = _safe_redirect_target(redirect)
    if cur:
        return RedirectResponse(url=target, status_code=302)
    return _tpl_login.TemplateResponse(
        request, "login.html",
        {"redirect": target, "active_nav": ""},
    )


@app.get("/accept-invite", response_class=HTMLResponse)
async def accept_invite_page(request: Request, token: str = ""):
    """Q7 邀请链接落地页 (公开, 不需登录). 验证 token 有效性."""
    from src.kid_app.auth import fetch_invite
    from datetime import datetime
    invite = fetch_invite(token) if token else None
    invite_info = None
    if invite:
        ea = invite.get("expires_at")
        # MySQL: PyMySQL 自动转 datetime 对象; SQLite: 返 str
        # 统一处理 (Sprint v3.3.2 修 dad 报 "token 失效" 实际是 datetime 类型判定 miss)
        ea_dt = None
        if isinstance(ea, datetime):
            ea_dt = ea
        elif isinstance(ea, str):
            try:
                ea_dt = datetime.fromisoformat(ea.replace(" ", "T") if "T" not in ea else ea)
            except (ValueError, TypeError):
                pass
        if ea_dt is not None:
            invite_info = {
                "role": invite["role"],
                "expires_at": ea_dt.strftime("%Y-%m-%d %H:%M"),
                "remaining_uses": invite["max_uses"] - invite["used_count"],
            }
    return _tpl_login.TemplateResponse(
        request, "accept-invite.html",
        {"token": token, "invite": invite_info,
         "active_nav": "", "ROLE_LABELS": {"student": "学习者", "family": "家人", "teacher": "老师"}},
    )


@app.get("/admin/reset-password", response_class=HTMLResponse)
async def admin_reset_password_page(request: Request):
    """dad 应急重置密码 (走 PIN=0905). 给忘了 dad 密码的 dad 用."""
    return _tpl_login.TemplateResponse(
        request, "admin-reset-password.html",
        {"active_nav": "", "ROLE_LABELS": {"dad": "管理员"}},
    )


@app.get("/admin-login", response_class=HTMLResponse)
async def admin_login_page(request: Request):
    """管理员登录页 (Sprint 26081003 v3.3): 红色徽章, 仅 role=dad 可登录."""
    return _tpl_login.TemplateResponse(
        request, "admin-login.html",
        {"active_nav": "", "ROLE_LABELS": {"dad": "管理员", "student": "学习者",
                                          "family": "家人", "teacher": "老师"}},
    )


@app.get("/change-password", response_class=HTMLResponse)
async def change_password_page(request: Request, user_id: str = "", redirect: str = "/"):
    """改密页 (公开 — 首次登录强制改密, URL 带 user_id)."""
    from src.kid_app.auth import get_current_user
    cur = await get_current_user(request)
    if cur and not user_id:
        user_id = str(cur["user_id"])
    return _tpl_login.TemplateResponse(
        request, "change-password.html",
        {"user_id": user_id, "redirect": _safe_redirect_target(redirect), "active_nav": ""},
    )


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    """首页 — 按角色重定向落地页; 未登录 → /login."""
    from src.kid_app.auth import get_current_user
    cur = await get_current_user(request)
    if not cur:
        return RedirectResponse(url="/login", status_code=302)
    target = "/report" if cur["role"] in ("family", "reviewer") else "/practice"
    return RedirectResponse(url=target, status_code=302)


@app.get("/gsap-demo", response_class=HTMLResponse)
def gsap_demo():
    demo_path = Path(__file__).parent.parent.parent / "gsap-demo.html"
    return HTMLResponse(demo_path.read_text())

ENCOURAGEMENTS = [
    "今天也要加油哦！💪",
    "吹笛子真好听 🎵",
    "坚持就是胜利 🏆",
    "爸爸相信你！🌟",
    "一天比一天进步 📈",
    "音乐小达人 🥁",
    "认真练习的样子真棒 👍",
    "加油！你是最棒的 ✨",
    "笛声悠扬，真好听 🎶",
    "练完就可以去玩啦 🎮",
    "今天的你比昨天更好 💐",
]

# 默认祝福语池（settings 表无数据时的 fallback）
_DEFAULT_BLESS_POOL = [
    {"main": "每一次练习",     "accent": "都是新的进步"},
    {"main": "坚持练习",       "accent": "让音乐自然流淌"},
    {"main": "今天的你",       "accent": "比昨天更棒"},
    {"main": "一步一步",       "accent": "奏出属于自己的旋律"},
    {"main": "认真吹过",       "accent": "就是最好的练习"},
    {"main": "每一次吹奏",     "accent": "都在靠近更好"},
    {"main": "认真对待",       "accent": "每一个音符"},
    {"main": "不必比较",       "accent": "你有你的节奏"},
    {"main": "慢慢积累",       "accent": "笛声会越来越好听"},
    {"main": "慢慢来",         "accent": "比较快"},
    {"main": "不怕慢",         "accent": "只怕站"},
    {"main": "音乐是",         "accent": "一辈子的朋友"},
    {"main": "吹笛真棒",       "accent": "为你鼓掌👏"},
    {"main": "音符在等你",     "accent": "去拥抱它"},
    {"main": "笛声响起",       "accent": "世界更美好"},
    {"main": "每天进步一点点", "accent": "就是最好的成长"},
    {"main": "练习时专注的你", "accent": "闪闪发光✨"},
    {"main": "音乐是魔法",     "accent": "你就是魔法师🪄"},
    {"main": "坚持吹奏",       "accent": "会越来越动听"},
    {"main": "累了休息一下",   "accent": "再继续也不迟"},
    {"main": "吹得真棒",       "accent": "再玩一会儿吧"},
    {"main": "音乐之路",       "accent": "你才刚开始"},
    {"main": "每个音符",       "accent": "都是小小的胜利"},
    {"main": "爸爸爱听",       "accent": "你吹的每一首曲子"},
    {"main": "不用和别人比",   "accent": "只要比昨天好"},
    {"main": "声音会说话",     "accent": "告诉世界你在"},
    {"main": "你的笛声",       "accent": "是家里最美的音乐"},
    {"main": "今天也坚持了",   "accent": "真了不起🌟"},
    {"main": "音乐相伴",       "accent": "快乐成长🎵"},
    {"main": "笛子会说",       "accent": "谢谢你的陪伴"},
    {"main": "吹久一些",         "accent": "也许会有新发现"},
    {"main": "小小的坚持",       "accent": "大大的收获"},
    {"main": "今天的笛声",       "accent": "比昨天更自信"},
    {"main": "音乐会记得",       "accent": "你每一次努力"},
    {"main": "吹出快乐就好",     "accent": "不用完美"},
    {"main": "你认真吹笛的样子", "accent": "特别好看"},
    {"main": "每一首都值得",     "accent": "为自己鼓掌"},
    {"main": "休息好了就继续",   "accent": "不着急"},
    {"main": "你的节奏",         "accent": "就是最好的节奏"},
    {"main": "笛声里有你的故事", "accent": "继续写下去"},
    {"main": "今天的练习",       "accent": "未来的你会感谢"},
    {"main": "喜欢就是最好的老师", "accent": "继续喜欢就好"},
    {"main": "嘴角上扬地吹",     "accent": "音乐也会开心"},
    {"main": "不着急长大",       "accent": "慢慢享受音乐"},
    {"main": "一首曲子",         "accent": "一个小小冒险"},
    {"main": "你已经很棒了",     "accent": "再吹一首试试"},
    {"main": "呼吸稳了",         "accent": "音色就稳了"},
    {"main": "每天一小步",       "accent": "一年一大步"},
    {"main": "累了就放下",       "accent": "明天再来"},
    {"main": "笛子在等你",       "accent": "每一天"},
    {"main": "妈妈最爱听",       "accent": "你练笛的声音"},
    {"main": "你吹笛的时候",     "accent": "眼睛会发光"},
    {"main": "慢慢吹",           "accent": "好好听"},
    {"main": "今天的风",         "accent": "会带着你的笛声飞很远"},
    {"main": "坚持的人",         "accent": "运气都不会差"},
    {"main": "从第一个音开始",   "accent": "世界就不一样了"},
    # ── 新增 24 条 (2026-06-22) ──
    {"main": "深吸一口气",       "accent": "让笛声更饱满"},
    {"main": "手指记住的",       "accent": "比脑子更多"},
    {"main": "吹错也没关系",     "accent": "重来就是勇气"},
    {"main": "今天多吹了一首",   "accent": "这就是进步"},
    {"main": "安静地吹一曲",     "accent": "世界都温柔了"},
    {"main": "嘴巴酸了",         "accent": "说明你在认真"},
    {"main": "第一个音最难",     "accent": "吹出来就好了"},
    {"main": "笛膜振动的瞬间",   "accent": "就是音乐在呼吸"},
    {"main": "慢练一遍",         "accent": "胜过快吹十遍"},
    {"main": "今天的练习",       "accent": "明天会记得"},
    {"main": "你和笛子",         "accent": "越来越默契了"},
    {"main": "吹完一首曲子",     "accent": "那种满足感真好"},
    {"main": "气息稳了",         "accent": "音色就好听了"},
    {"main": "闭上眼睛吹",       "accent": "感受声音在飞"},
    {"main": "高音上去了",       "accent": "又突破了一点"},
    {"main": "练完记得喝水",     "accent": "照顾好自己"},
    {"main": "你吹的每个音",     "accent": "爸爸都听得见"},
    {"main": "今天比昨天",       "accent": "多坚持了一分钟"},
    {"main": "笛声是你的语言",   "accent": "不需要翻译"},
    {"main": "坐在那里吹笛",     "accent": "时间变得好慢"},
    {"main": "新的曲子",         "accent": "新的冒险开始了"},
    {"main": "你练笛的样子",     "accent": "是家里最好的风景"},
    {"main": "今天吹得开心吗",   "accent": "开心就好"},
    {"main": "每一次呼吸",       "accent": "都在为音乐准备"},
]


def _get_bless_pool() -> list[dict]:
    """从 settings 表读取 bless_pool，fallback 到默认列表"""
    try:
        raw = db.get_setting("bless_pool")
        if raw:
            import json as _json
            return _json.loads(raw)
    except Exception:
        pass
    return _DEFAULT_BLESS_POOL


# 可配置的准备步骤（后端可通过设置表动态调整）
PREPARE_STEPS = [
    {"title": "热身呼吸",    "desc": "深呼吸 3~5 次，放松身体，让气息更顺畅。", "color": "sage"},
    {"title": "基础音阶练习", "desc": "从低音到高音慢速吹奏，熟悉指法位置。",    "color": "rose"},
    {"title": "复习老师要求", "desc": "查看本周练习重点，有针对性地练习。",        "color": "lavender"},
]


def _bless_for_today() -> dict:
    """每次调用随机选一条（每次打开页面都会刷新）"""
    import random
    pool = _get_bless_pool()
    return random.choice(pool)


def _daily_encouragement() -> str:
    """按今天日期 seed 选固定的鼓励语（同一天刷新也同一条）"""
    today = dt.date.today()
    seed = today.year * 10000 + today.month * 100 + today.day
    idx = seed % len(ENCOURAGEMENTS)
    return ENCOURAGEMENTS[idx]


def _build_steps_html(steps: list[dict]) -> str:
    """把步骤列表渲染成 HTML card 字符串"""
    html = ""
    for i, step in enumerate(steps, 1):
        cid = step['color']
        html += f"""
  <div class="step-card" id="step{i}" onclick="toggleStep(this)">
    <div class="step-num {cid}">{i}</div>
    <div class="step-body">
      <h3 class="step-title">{step['title']}</h3>
      <p class="step-desc">{step['desc']}</p>
    </div>
    <div class="step-check" id="check{i}">✓</div>
  </div>"""
    return html


@app.get("/prepare", response_class=HTMLResponse)
def prepare_page():
    today = dt.date.today()
    ws = week_start_of(today)

    # 祝福语
    bless = _bless_for_today()

    # 本周老师要求
    assign = db.get_weekly_assignment_for_week(today)
    assign_images = []
    assign_videos = []
    if assign and assign.get("items"):
        assign_eyebrow = f"本周练习要求 · 第 {assign.get('stage_order', '?')} 期"
        stage_start = assign.get('stage_start', today)
        stage_end   = assign.get('stage_end', today)
        # 确保 start ≤ end（数据可能有误，统一兜底）
        if stage_start and stage_end:
            if hasattr(stage_start, 'strftime') and hasattr(stage_end, 'strftime'):
                if stage_start > stage_end:
                    stage_start, stage_end = stage_end, stage_start
                assign_title = f"{stage_start.strftime('%m月%d日')} ~ {stage_end.strftime('%m月%d日')}"
            else:
                assign_title = str(stage_start) + " ~ " + str(stage_end)
        else:
            assign_title = "本周练习安排"
        assign_items_html = ""
        for it in assign["items"]:
            req = it.get('requirements') or it.get('requirement', '')
            reqs = req.split("\n") if req else []
            req_lines = "".join(f"      <li>{r}</li>\n" for r in reqs)
            assign_items_html += f"""<div class="assign-subject">
        <div class="assign-subject-header">
          <span class="assign-subject-name">{it['item']}</span>
        </div>
        <ul class="assign-subject-reqs">
{req_lines}
        </ul>
      </div>
"""
        assign_images = assign.get("images", []) or []
        assign_videos = assign.get("videos", []) or []
    else:
        assign_eyebrow  = "本周老师要求"
        assign_title    = "暂无老师要求"
        assign_items_html = "<li>直接开始练习吧！🎵</li>"

    weekday_names = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

    return render(
        "prepare",
        active_nav="prepare",  # sidebar: 准备 (默认高亮, prepare 是落地页)
        eyebrow="竹笛练习准备",
        bless_main=bless["main"],
        bless_accent=bless["accent"],
        today_str=today.strftime("%m月%d日"),
        weekday=weekday_names[today.weekday()],
        streak=streak_days(),
        encouragement=_daily_encouragement(),
        enc_list_json=json.dumps(_get_bless_pool()),
        steps_html=_build_steps_html(PREPARE_STEPS),
        assign_eyebrow=assign_eyebrow,
        assign_title=assign_title,
        assign_items_html=assign_items_html,
        assign_images=assign_images,
        assign_videos=assign_videos,
        cta_title="准备好啦！",
        cta_sub="三个步骤都完成后，开始今天的练习。",
        cta_btn_text="开始行动",
    )

@app.get("/practice", response_class=HTMLResponse)
def practice_page(request: Request):
    today = dt.date.today()
    items = db.get_practice_items(active_only=True, include_archived=False)
    categories = practice_module.get_categories()

    # 本周老师要求（date 字段转字符串避免 JSON 序列化报错）
    assign = db.get_weekly_assignment_for_week(today)
    import json as _json
    if assign:
        assign = dict(assign)
        for k in ('lesson_date', 'stage_start', 'stage_end'):
            if assign.get(k):
                assign[k] = str(assign[k])
    assign_json = _json.dumps(assign) if assign else "null"

    assign_item_names = {}
    if assign and assign.get("items"):
        for a in assign["items"]:
            req = a.get('requirements') or a.get('requirement', '')
            metro = a.get('metronome', '')
            assign_item_names[a["item"]] = {'req': req, 'metro': metro}

    # 建立 practice_item_id → {req, metro} 的映射（精确匹配）
    assign_by_pi_id = {}
    if assign and assign.get("items"):
        for a in assign["items"]:
            pid = a.get("item_id")
            if pid:
                req = a.get('requirements') or a.get('requirement', '')
                metro = a.get('metronome', '')
                assign_by_pi_id[pid] = {'req': req, 'metro': metro}

    def _find_requirement(item_name):
        """精确匹配 name（不用模糊，避免 '长音' 错误匹配 '吸气长音'）"""
        return assign_item_names.get(item_name, {})

    cat_map = {c["id"]: c["name"] for c in categories}
    by_cat = {}
    for it in items:
        cid = it.get("category_id")
        cat = cat_map.get(cid, "Other")
        if cat not in by_cat:
            by_cat[cat] = []
        by_cat[cat].append(it)

    items_html = ""
    for cat, cat_items in sorted(by_cat.items(), key=lambda x: next((c["sort_order"] for c in categories if c["name"] == x[0]), 99)):
        cat_count = len(cat_items)
        items_html += "<h3>" + cat + "<span class='cat-count'>" + str(cat_count) + "</span></h3>"
        items_html += "<div class='item-grid'>"
        for it in sorted(cat_items, key=lambda x: x.get("sort_order", 0)):
            name = it["name"]
            pid = it.get("item_id")
            req_info = assign_by_pi_id.get(pid) or _find_requirement(name)
            req_text = req_info.get('req', '') if isinstance(req_info, dict) else req_info
            metro_text = req_info.get('metro', '') if isinstance(req_info, dict) else ''
            combined = (metro_text + '  ' if metro_text else '') + req_text
            has_req = bool(combined)
            has_req_class = "has-req" if has_req else ""
            req_dot = "<span class='req-dot'></span>" if has_req else ""
            # content_options 可能是结构化 JSON：属性里只放纯名称，避免 JSON 片段漏进 DOM
            content_opts = ",".join(practice_module.session_names(it.get("content_options"))).replace("'", "&#39;")
            items_html += (
                "<button class='item-btn " + has_req_class + "' data-id='" + str(it["item_id"]) + "' "
                + "data-req='" + combined.replace("'", "&#39;") + "' "
                + "data-name='" + name.replace("'", "&#39;") + "' "
                + "data-content-options='" + content_opts + "' "
                + "onclick=\"selectItem('" + name.replace("'", "\\'") + "', " + str(it["item_id"]) + ", this, event)\">"
                + req_dot
                + "<span class='btn-name'>" + name + "</span>"
                + "</button>"
            )
        items_html += "</div>"

    if not items_html:
        items_html = "<p style='color:#7F8C8D;text-align:center;'>No practice items. Ask dad to add via dizical practice config</p>"

    today_p = db.get_daily_practice(today)
    # F2: 首屏与「保存后」同口径（口径 B —— 不足 1 分钟显示秒，用秒真值格式化）
    today_secs = total_seconds_of_practice(today_p)
    today_text = fmt_dur(today_secs) or "0分"

    # ── 科目摘要 ──
    subject_info_dict = {}
    for it in items:
        name = it["name"]
        pid = it["item_id"]
        info = get_subject_info(name)
        if info:
            subject_info_dict[pid] = {
                "emoji": info["emoji"],
                "title": info["title"],
                "one_liner": info["one_liner"],
                "what": info.get("what", ""),
                "how": info.get("how", []),
                "why": info.get("why", ""),
                "story": info.get("story", ""),
                "tip": info.get("tip", ""),
            }

    subject_info_json = json.dumps(subject_info_dict, ensure_ascii=False)

    # 左侧「练习」目录下的子项：练习助手(timer) / 练习助手NEW(dsh)。
    # 子项靠 query 参数定位；未带参数时默认高亮 NEW（与页面默认落点一致）。
    practice_sub = request.query_params.get("tab") if request.query_params.get("tab") in ("timer", "dsh") else "dsh"

    return render(
        "practice",
        active_nav="practice",  # sidebar: 练习
        practice_sub=practice_sub,
        child_name=child_name(),
        items_html=items_html,
        today_seconds=today_secs,
        today_text=today_text,
        assign_json=assign_json,
        today_date=today.isoformat(),
        subject_info_json=subject_info_json,
        dsh_v=dsh_cache_bust(),  # 练习助手 iframe 的 ?v= 缓存绕过参数
    )

@app.get("/practice-dsh", response_class=HTMLResponse)
def practice_dsh_page():
    # demo v3.21 落地页：这份 HTML 与配套静态资源在迭代中被反复替换，
    # 浏览器缓存旧版会表现为「破图 + 原生滑杆 + 数字消失」（卡片内 CSS/JS 未加载）。
    # 页面本体禁用缓存，iframe 的 ?v= 强制取新（值从 DSH_VERSION 自动派生）。
    # X-Dsh-Build 同样从 DSH_VERSION 派生，升版时不会与页面显示的版本脱节。
    return HTMLResponse(
        content=render("practice-dsh", dsh_v=dsh_cache_bust()),
        headers={
            "Cache-Control": "no-store, must-revalidate",
            "X-Dsh-Build": dsh_version(),
        },
    )

@app.get("/achievements", response_class=HTMLResponse)
def achievements_page():
    today = dt.date.today()

    # ── 卡片1: 本周目标进度 ─────────────────────────────
    week_pct, week_pct_text = _week_progress()

    # ── 卡片2: 练习看板 ────────────────────────────────
    # 连续练习：从今天往前倒查，遇0分钟即停
    streak = _calc_current_streak()
    yesterday_secs = _calc_yesterday_seconds()
    yesterday_prev_secs = _calc_yesterday_seconds(days_ago=2)  # 前天

    week_mins, week_days_count = _calc_week_mins_and_days()
    # 上周：找上一条 weekly_assignment（stage_order = 当前stage_order - 1）
    ws_cur, we_cur = _get_current_week_range()
    # 找当前周的 stage_order
    conn = db._get_connection()
    cur_week_row = db_adapter.execute(conn, """
        SELECT stage_order FROM weekly_assignments
        WHERE ? >= stage_start
          AND (stage_end IS NULL OR ? <= stage_end)
        LIMIT 1
    """, (today.isoformat(), today.isoformat())).fetchone()
    week_days_prev = 0
    if cur_week_row and cur_week_row[0] is not None:
        cur_order = cur_week_row[0]
        prev_week_row = db_adapter.execute(conn, """
            SELECT stage_start, stage_end FROM weekly_assignments
            WHERE stage_order = ?
            LIMIT 1
        """, (cur_order - 1,)).fetchone()
        if prev_week_row:
            ps = _as_date(prev_week_row[0])
            pe = _as_date(prev_week_row[1])
            practices_prev = db.get_daily_practices_in_range(ps, pe)
            week_days_prev = len([p for p in practices_prev if p.get("total_minutes", 0) > 0])

    month_mins, month_days_count = _calc_month_mins_and_days()
    # 上月同日期范围（4/1-5/20 vs 5/1-5/20）
    prev_month = today.month - 1 if today.month > 1 else 12
    prev_year = today.year if today.month > 1 else today.year - 1
    month_start_prev = dt.date(prev_year, prev_month, 1)
    month_end_prev = min(today - dt.timedelta(days=28), dt.date(prev_year, prev_month, 1) + dt.timedelta(days=29))
    # 确保不超出今天所在月的实际范围
    month_end_prev = min(month_end_prev, dt.date(today.year, today.month, today.day))
    practices_m_prev = db.get_daily_practices_in_range(month_start_prev, month_end_prev)
    month_days_prev = len([p for p in practices_m_prev if p.get("total_minutes", 0) > 0])

    # 环比文字
    yd_diff_txt, yd_pos = _ring_diff(
        yesterday_secs, yesterday_prev_secs, "分", ref_period="前天", as_seconds=True,
    )
    wm_diff_txt, wm_pos = _ring_diff(week_days_count, week_days_prev)
    # 月份对比：用上月月份名称（如"4月"）
    prev_month_name = f"{prev_month}月"
    mm_diff_txt, mm_pos = _ring_diff(month_days_count, month_days_prev, ref_period=prev_month_name)

    # ── 卡片3: 勋章展示 (2 tab: milestone + seasonal) ────
    milestone_tab_html = _milestone_html("milestone", sort_by_achieved_at=True)
    seasonal_tab_html = _milestone_html("seasonal", sort_by_achieved_at=True)

    # ── 练习看板后3格：TOP项目展示 ───────────────────
    last_top = _calc_last_practice_top(2)
    week_top = _calc_week_top(2)
    month_top = _calc_month_top(2)

    # 拆解为扁平变量（_calc_last_practice_top 等返回扁平字段）
    last_date = last_top["date"]
    last_top1_name = last_top["top1_name"]
    last_top1_mins = last_top["top1_mins"]
    last_top2_name = last_top["top2_name"]
    last_top2_mins = last_top["top2_mins"]

    week_date = week_top["date"]
    week_top1_name = week_top["top1_name"]
    week_top1_mins = week_top["top1_mins"]
    week_top2_name = week_top["top2_name"]
    week_top2_mins = week_top["top2_mins"]

    month_date = month_top["date"]
    month_top1_name = month_top["top1_name"]
    month_top1_mins = month_top["top1_mins"]
    month_top2_name = month_top["top2_name"]
    month_top2_mins = month_top["top2_mins"]

    return render(
        "achievements",
        active_nav="achievements",  # sidebar: 成就
        child_name=child_name(),
        week_pct=week_pct,
        week_pct_text=week_pct_text,
        streak=str(streak),
        streak_unit="天",
        streak_label="已连续练习",
        yesterday_mins=fmt_dur(yesterday_secs) or "0分",
        yesterday_unit="",
        yesterday_label="昨天练习",
        yesterday_diff=yd_diff_txt,
        yesterday_pos="up" if yd_pos else "",
        week_days=str(week_days_count),
        week_unit="天",
        week_label="本周练习",
        week_diff=wm_diff_txt,
        week_pos="up" if wm_pos else "",
        month_days=str(month_days_count),
        month_unit="天",
        month_label="本月练习",
        month_diff=mm_diff_txt,
        month_pos="up" if mm_pos else "",
        last_date=last_date,
        last_top1_name=last_top1_name,
        last_top1_mins=fmt_dur(last_top1_mins),
        last_top2_name=last_top2_name,
        last_top2_mins=fmt_dur(last_top2_mins),
        week_date=week_date,
        week_top1_name=week_top1_name,
        week_top1_mins=fmt_dur(week_top1_mins),
        week_top2_name=week_top2_name,
        week_top2_mins=fmt_dur(week_top2_mins),
        month_date=month_date,
        month_top1_name=month_top1_name,
        month_top1_mins=fmt_dur(month_top1_mins),
        month_top2_name=month_top2_name,
        month_top2_mins=fmt_dur(month_top2_mins),
        milestone_tab_html=milestone_tab_html,
        seasonal_tab_html=seasonal_tab_html,
        milestone_html=milestone_tab_html,
    )

@app.get("/badges", response_class=HTMLResponse)
def badges_page():
    """勋章墙完整页（成就殿堂）— milestone 类型 badge"""
    import json as _json
    from src.achievement_definitions import calc_all, get_achievements_by_type

    conn = db._get_connection()

    # ── 统一 calc_all() ───────────────────────────────────────────
    results = calc_all()   # dict[aid] → CalcResult

    # ── 读所有需要展示的 achievements（排除神秘/晋级等纯统计类） ──────
    # Sprint 26091201 feat/badge-3d-ccg B-1: 多取 a.card_theme, 走 resolve_card_theme 兜底
    # sprint 26091301 B1: 多取 a.card_no (图鉴编号, 前端 No.%03d 展示)
    # sprint 26091401 F1: card_no / story_short 同样按实际列拼 (缺列不引用)
    _opt_cols = _ach_optional_cols(conn, "card_no", "story_short")
    cur = db_adapter.execute(conn,
        "SELECT id, name, type, category, description, threshold, cond_text, "
        "unlock_strategy, achieved_at_override, card_theme, card_stars"
        + "".join(", " + _c for _c in _opt_cols)
        + " FROM achievements "
        "WHERE category IN ('milestone', '突破', '巅峰', '执着', '段位', '晋级', '神秘', 'seasonal') "
        "ORDER BY sort_order")
    cols = [d[0] for d in cur.description]
    ach_rows = [dict(zip(cols, row)) for row in cur.fetchall()]

    # 构建 badge 列表 (PR-B: badge_url 改读 DB + cache 60s)
    badges = []
    # 2026-08-07 sprint 26080702: 提前查一次当前赛季 (避免每个 badge 都查 SQL)
    current_season = _get_current_season(conn)
    # Sprint 26091201 B-1: 兜底链解析 card_theme
    from src.kid_app.badge_theme import resolve_card_stars, resolve_card_theme
    for ach in ach_rows:
        aid = ach["id"]
        res = results.get(aid)
        if res is None:
            continue

        # V2.6 (2026-06-16) feat/badge-achieved-at-override:
        # 纪念章/表彰型徽章不走 calc, 直接读 achievement_stats.achieved + achievements.achieved_at_override
        # 触发条件: (a) unlock_strategy ∈ {'immediate','manual'} (PR #101 + 2026-10-20 manual), 或 (b) achieved_at_override 非 NULL
        from src.achievement_definitions import commemorative_result, is_commemorative_badge
        is_commemorative = is_commemorative_badge(ach)
        if is_commemorative:
            # P0-2026-08-06: 切云后 MySQL 不认 `?` 占位符 → 走统一入口自动转 %s
            cur = db_adapter.execute(conn,
                "SELECT achieved, achieved_at FROM achievement_stats WHERE achievement_id=?", (aid,))
            res = commemorative_result(ach, cur.fetchone())

        badges.append({
            "id": aid,
            "name": ach["name"],
            "typ": ach["type"],   # 中文标签（突破/巅峰/执着/段位/晋级）
            "group": ach["category"],  # milestone / seasonal
            # 2026-08-03 拍板: 考级类独立 tab — id 前缀 grade_ 单独分组
            "display_group": "grade" if aid.startswith("grade_") else ach["category"],
            "description": ach["description"],
            "condition": res.condition,
            "cond_text": ach.get("cond_text") or "",  # V2.2 (2026-06-15) feat/badge-cond-text
            "achieved": res.achieved,
            # P0-2026-08-06: MySQL 返 datetime → 统一转 str (json.dumps 需要)
            "achieved_at": str(res.achieved_at) if res.achieved_at is not None else None,
            "badge_url": get_badge_url(aid),
            "unlock_strategy": ach.get("unlock_strategy") or "calc",
            "achieved_at_override": str(ach.get("achieved_at_override")) if ach.get("achieved_at_override") else "",
            "card_theme": resolve_card_theme(
                badge_type=ach.get("type"),
                card_theme=ach.get("card_theme"),
                category=ach.get("category"),
            ),
            # dad image#9/4: 星级 (后端字段, 前端只钳位)
            "card_stars": resolve_card_stars(
                card_stars=ach.get("card_stars"),
                badge_type=ach.get("type"),
                category=ach.get("category"),
            ),
            # sprint 26091301 B1: 图鉴编号 (可空 — 未回填时前端显示 '—')
            "card_no": ach.get("card_no"),
            # sprint 26091401 F1: 卡背「典故·短板」(≤60 字; 空 → 前端回落长 description)
            "story_short": ach.get("story_short") or "",
            # 2026-08-07 sprint 26080702: seasonal badge 显示「当前第N赛季 + 累计获取次数」文案
            "season_info": (
                f"当前第 {current_season.get('order', '?')} 赛季 ("
                # fix-2026-08-07 sprint 26080702 follow-up: MySQL date 返 datetime → str()[:10] 取日期段
                # (避免 '2026.08.02 00:00:00' 默认时间泄露, 跟 pitfall 35 一致)
                f"{str(current_season.get('start', '?'))[:10].replace('-', '.')} - "
                f"{str(current_season.get('end', '?'))[:10].replace('-', '.')}), "
                f"已累计获取 {res.extra_count if res.extra_count is not None else 0} 次"
            ) if ach["category"] == "seasonal" and current_season else "",
        })

    # 分离已解锁/未解锁，各按 achieved_at 降序
    def sort_key(b):
        # P0-2026-08-06: MySQL 返 datetime / SQLite 返 str → 统一转 str 才能比较
        if b["achieved_at"] is None:
            return (1, "")
        return (0, str(b["achieved_at"]))

    unlocked = sorted([b for b in badges if b["achieved"]], key=sort_key, reverse=True)
    locked   = sorted([b for b in badges if not b["achieved"]], key=sort_key, reverse=True)
    sorted_badges = unlocked + locked

    total_count   = len(badges)
    earned_count = len(unlocked)

    return render("badges",
        child_name=child_name(),
        data_json=_json.dumps(sorted_badges, ensure_ascii=False),
        total_count=total_count,
        earned_count=earned_count,
    )


@app.get("/report/stage-print", response_class=HTMLResponse)
def report_stage_print_page(request: Request):
    """Stage 维 session 明细打印页 (A4 单页). 独立页可查历史 stage."""
    return render("stage-print", child_name=child_name())


@app.get("/report", response_class=HTMLResponse)
def report_page(request: Request, month: Optional[str] = None):
    """
    练习报告页 (feat/happy-month-switch):
    - `month=YYYY-MM` 可选查询参数; 缺省=当前月; 非法值 fallback 当前月
    - 模板显示左右箭头月份切换器; 当月锁住右箭头
    """
    today = dt.date.today()

    # 解析 month 参数 (YYYY-MM), fallback 当前月
    if month:
        try:
            parts = month.split("-")
            view_year = int(parts[0])
            view_month = int(parts[1])
            if not (1 <= view_month <= 12) or view_year < 2000 or view_year > today.year + 1:
                raise ValueError
            # 未来月 fallback 当前月
            if (view_year, view_month) > (today.year, today.month):
                view_year, view_month = today.year, today.month
        except (IndexError, ValueError):
            view_year, view_month = today.year, today.month
    else:
        view_year, view_month = today.year, today.month

    data = practice_module.get_month_summary(view_year, view_month)

    start = dt.date(view_year, view_month, 1)
    if view_month == 12:
        end = dt.date(view_year + 1, 1, 1) - dt.timedelta(days=1)
    else:
        end = dt.date(view_year, view_month + 1, 1) - dt.timedelta(days=1)

    practices = {}
    for p in db.get_daily_practices_in_range(start, end):
        # P0-2026-08-07: MySQL date 返 datetime → 统一 str key (YYYY-MM-DD), SQLite 是 str
        d_key = p["date"].strftime('%Y-%m-%d') if hasattr(p["date"], 'strftime') else str(p["date"])[:10]
        practices[d_key] = p

    cal_html = ""
    for _ in range(start.weekday()):
        cal_html += "<div class='cal-day empty'></div>"
    for d in range(1, end.day + 1):
        day_date = dt.date(view_year, view_month, d)
        key = day_date.isoformat()
        p = practices.get(key)
        mins = p["total_minutes"] if p else 0
        # 颜色带仍按分钟。格子文字用 mm:ss（0 秒不显示）。
        cell_short = short_dur(total_seconds_of_practice(p) if p else 0)
        if mins == 0:
            cls = "cal-day"
            label = '<span class="day-num">' + str(d) + '</span><span class="sel-bar"></span>'
        elif mins < 20:
            cls = "cal-day low"
            label = '<span class="day-num">' + str(d) + '<br><small>' + cell_short + '</small></span><span class="sel-bar"></span>'
        elif mins < 40:
            cls = "cal-day mid"
            label = '<span class="day-num">' + str(d) + '<br><small>' + cell_short + '</small></span><span class="sel-bar"></span>'
        else:
            cls = "cal-day high"
            label = '<span class="day-num">' + str(d) + '<br><small>' + cell_short + '</small></span><span class="sel-bar"></span>'
        if day_date == today:
            cls += " today"
        cal_html += "<div class='" + cls + "' data-date='" + key + "'>" + label + "</div>"

    # 月份切换器上下文 (feat/happy-month-switch)
    is_current_month = (view_year == today.year and view_month == today.month)
    if view_month == 1:
        prev_year, prev_month = view_year - 1, 12
    else:
        prev_year, prev_month = view_year, view_month - 1
    if view_month == 12:
        next_year, next_month = view_year + 1, 1
    else:
        next_year, next_month = view_year, view_month + 1

    return render(
        "report",
        active_nav="dashboard",  # sidebar: Dashboard (report 页面对应 Dashboard)
        child_name=child_name(),
        month_str=f"{view_year}/{view_month:02d}",
        total_mins=fmt_dur(pick_seconds(data.get("total_seconds"), data["total_minutes"])) or "0分",
        practice_days=str(data["practice_days"]),
        cal_html=cal_html,
        # 月份切换器
        prev_month=f"{prev_year}-{prev_month:02d}",
        next_month=f"{next_year}-{next_month:02d}",
        is_current_month=is_current_month,
        current_month_label=today.strftime("%Y/%m"),
    )

# ─── PIN 验证 ───────────────────────────────────────────────────────────────
def get_setting(key, default=""):
    try:
        return db.get_setting(key) or default
    except Exception:
        return default


def set_setting(key, value):
    """写 settings 表 (跟 get_setting 对称, Sprint 09 PR-A)."""
    db.set_setting(key, value)


@app.get("/api/bless-pool", response_class=JSONResponse)
def api_get_bless_pool():
    """返回当前祝福语池（需 PIN 验证）"""
    pin = get_setting("dad_pin")
    if not pin:
        pool = _get_bless_pool()
        return JSONResponse({"pool": pool})
    # 无 PIN 时也返回池内容（编辑需验证）
    return JSONResponse({"pool": _get_bless_pool()})


@app.put("/api/bless-pool", response_class=JSONResponse)
async def api_put_bless_pool(request: Request):
    """更新祝福语池（需 PIN 验证）"""
    body = json.loads(await request.body())
    pin = body.get("pin", "")
    stored_pin = get_setting("dad_pin")
    if stored_pin and pin != stored_pin:
        return JSONResponse({"ok": False, "error": "PIN 不对"}, status_code=401)

    new_pool = body.get("pool", [])
    if not isinstance(new_pool, list):
        return JSONResponse({"ok": False, "error": "格式错误"}, status_code=400)

    db.set_setting("bless_pool", json.dumps(new_pool, ensure_ascii=False))
    return JSONResponse({"ok": True})

@app.post("/api/verify-pin")
async def api_verify_pin(request: Request):
    body = json.loads(await request.body())
    pin = body.get("pin", "")
    stored_pin = get_setting("dad_pin")
    if stored_pin and pin == stored_pin:
        return JSONResponse({"ok": True, "role": "dad"})
    return JSONResponse({"ok": False}, status_code=401)

@app.get("/praise", response_class=HTMLResponse)
def praise_page():
    # 重定向到配置管理台
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url="/config", status_code=302)


# ─── 注册配置管理台路由 ─────────────────────────────────────────────────────
from src.kid_app.routes.config import router as config_router
app.include_router(config_router)

# ─── 注册 Item 级 Session 备选库路由 (Sprint 26122902) ──────────────────────
from src.kid_app.routes.session_library import router as session_library_router
app.include_router(session_library_router)

# ─── 注册 Badge 制作工作流路由 (V2, 2026-06-12 重构) ─────────────
# V2 简化: routes/badge_workflow.py 只 3 端点 (draft / commit-from-draft / discoveries)
# V1 9 端点 + routes/badge_batch.py 整文件删 (批量模式 V2 不做)
from src.kid_app.routes.badge_workflow import router as badge_workflow_router
app.include_router(badge_workflow_router)

# P2-6: /config/api/badge/* 统一鉴权失败响应 (保持前端读 data.ok / data.error 的契约不变)。
# 由 routes/badge_workflow.require_badge_push_auth 依赖抛出。
from src.kid_app.routes.badge_workflow import BadgeAuthRequired as _BadgeAuthRequired  # noqa: E402


@app.exception_handler(_BadgeAuthRequired)
async def _badge_auth_required_handler(request, exc):  # noqa: ANN001
    from fastapi.responses import JSONResponse as _JR
    return _JR({"ok": False, "error": "需要 dad 登录或 PIN"}, status_code=401)

# Sprint 26091101 feat/badge-3d-ccg: 注册徽章领取 API
# 全局拦截弹窗数据源 + 入库幂等领取 (走 practice_audit_log 审计)
from src.kid_app.routes.badge_claim import router as badge_claim_router
app.include_router(badge_claim_router)

# ─── 注册 minip (微信小程序) 专用路由 ─────────────────────────────────────
# dizical-minip 项目: 只新增端点，不影响现有功能
from src.kid_app.routes.minip_api import router as minip_router
app.include_router(minip_router)

# Sprint 26081003: 注册 web 用户体系路由
from src.kid_app.routes.auth_web import router as auth_web_router
from src.kid_app.routes.config_users import router as config_users_router
app.include_router(auth_web_router)
app.include_router(config_users_router)
