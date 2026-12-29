"""Item 级练习环节（session）备选库 REST API 路由.

端点 (prefix=/config/api/practice):
  GET    /config/api/practice/items/{item_id}/session-library
  PUT    /config/api/practice/items/{item_id}/session-library                  (dad 鉴权)
  POST   /config/api/practice/items/{item_id}/session-library/{entry_id}/duplicate (dad 鉴权)
  DELETE /config/api/practice/items/{item_id}/session-library/{entry_id}       (dad 鉴权)

注意:
- /config/api/ 在全局中间件中处于公开白名单，因此全部写端点必须在端点内显式校验 dad 角色
  （匿名 401 / 非 dad 403）。
- 通过 `import src.database as db_module` 动态引用 `db_module.db`，确保 pytest monkeypatch 生效。
"""

from __future__ import annotations

import json
import logging
from typing import Optional

from fastapi import APIRouter, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

import src.database as db_module
from src import practice_session_library as lib_module

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/config/api/practice", tags=["practice-session-library"])


async def _require_dad(request: Request) -> Optional[JSONResponse]:
    """写端点鉴权：匿名 401，非 dad（student/guest/family/reviewer 等）403."""
    from src.kid_app import auth as auth_module

    user = await auth_module.get_current_user(request)
    if not user:
        user = await auth_module.get_mp_current_user(request)
    if not user:
        return JSONResponse({"ok": False, "error": "未登录"}, status_code=401)
    if user.get("role") != "dad":
        return JSONResponse({"ok": False, "error": "仅管理员可修改"}, status_code=403)
    return None


def _item_exists(item_id: int) -> bool:
    items = db_module.db.get_practice_items(active_only=False, include_archived=True)
    return any(int(i["item_id"]) == int(item_id) for i in items)


@router.get("/items/{item_id}/session-library")
def api_get_item_session_library(item_id: int):
    """获取某科目的完整 session 备选库（含隐藏项），首次访问自动回填历史 content_options."""
    try:
        if not _item_exists(item_id):
            return JSONResponse({"ok": False, "error": "小科目不存在"}, status_code=404)
        entries = lib_module.list_item_library(item_id)
        visible_count = sum(1 for e in entries if e["is_visible"])
        return JSONResponse(
            jsonable_encoder(
                {
                    "ok": True,
                    "item_id": item_id,
                    "entries": entries,
                    "visible_count": visible_count,
                    "total_count": len(entries),
                }
            )
        )
    except Exception as e:
        logger.exception("GET session-library failed for item_id=%s", item_id)
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


@router.put("/items/{item_id}/session-library")
async def api_save_item_session_library(item_id: int, request: Request):
    """保存某科目的 session 备选库与本次展示开关（隐藏 ≠ 删除），并同步 content_options."""
    denied = await _require_dad(request)
    if denied is not None:
        return denied

    try:
        raw_body = await request.body()
        body = json.loads(raw_body) if raw_body else {}
    except Exception:
        return JSONResponse({"ok": False, "error": "JSON 解析失败"}, status_code=400)

    if not isinstance(body, dict) or "entries" not in body:
        return JSONResponse({"ok": False, "error": "缺少 entries 字段"}, status_code=400)

    try:
        if not _item_exists(item_id):
            return JSONResponse({"ok": False, "error": "小科目不存在"}, status_code=404)

        result = lib_module.save_item_library(item_id, body.get("entries"))
        return JSONResponse(
            jsonable_encoder(
                {
                    "ok": True,
                    "item_id": item_id,
                    "entries": result["entries"],
                    "sessions": result["visible_sessions"],
                    "content_options": result["content_options"],
                    "visible_count": result["visible_count"],
                    "total_count": result["total_count"],
                }
            )
        )
    except ValueError as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=400)
    except Exception as e:
        logger.exception("PUT session-library failed for item_id=%s", item_id)
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


@router.post("/items/{item_id}/session-library/{entry_id}/duplicate")
async def api_duplicate_item_session_library_entry(
    item_id: int,
    entry_id: int,
    request: Request,
):
    """基于已有备选条目复制出新条目（默认 is_visible=1，预填源 BPM/音符/要求）."""
    denied = await _require_dad(request)
    if denied is not None:
        return denied

    new_name: Optional[str] = None
    try:
        raw_body = await request.body()
        if raw_body and raw_body.strip():
            body = json.loads(raw_body)
            if isinstance(body, dict) and body.get("name") is not None:
                new_name = str(body.get("name"))
    except Exception:
        return JSONResponse({"ok": False, "error": "JSON 解析失败"}, status_code=400)

    try:
        if not _item_exists(item_id):
            return JSONResponse({"ok": False, "error": "小科目不存在"}, status_code=404)

        result = lib_module.duplicate_library_entry(item_id, entry_id, new_name=new_name)
        return JSONResponse(
            jsonable_encoder(
                {
                    "ok": True,
                    "item_id": item_id,
                    "entry": result["entry"],
                    "entries": result["entries"],
                    "sessions": result["visible_sessions"],
                    "content_options": result["content_options"],
                    "visible_count": result["visible_count"],
                    "total_count": result["total_count"],
                }
            )
        )
    except KeyError as e:
        return JSONResponse({"ok": False, "error": str(e.args[0] if e.args else "备选环节不存在")}, status_code=404)
    except ValueError as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=400)
    except Exception as e:
        logger.exception("POST duplicate session-library failed for item_id=%s entry_id=%s", item_id, entry_id)
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


@router.delete("/items/{item_id}/session-library/{entry_id}")
async def api_delete_item_session_library_entry(
    item_id: int,
    entry_id: int,
    request: Request,
):
    """显式彻底删除备选库中的单条记录并同步重算 content_options."""
    denied = await _require_dad(request)
    if denied is not None:
        return denied

    try:
        if not _item_exists(item_id):
            return JSONResponse({"ok": False, "error": "小科目不存在"}, status_code=404)

        result = lib_module.delete_library_entry(item_id, entry_id)
        return JSONResponse(
            jsonable_encoder(
                {
                    "ok": True,
                    "item_id": item_id,
                    "deleted_id": result["deleted_id"],
                    "entries": result["entries"],
                    "sessions": result["visible_sessions"],
                    "content_options": result["content_options"],
                    "visible_count": result["visible_count"],
                    "total_count": result["total_count"],
                }
            )
        )
    except KeyError as e:
        return JSONResponse({"ok": False, "error": str(e.args[0] if e.args else "备选环节不存在")}, status_code=404)
    except Exception as e:
        logger.exception("DELETE session-library failed for item_id=%s entry_id=%s", item_id, entry_id)
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)
