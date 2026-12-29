"""配置管理台路由 - 练习科目配置"""

import json
import logging
import re
import shutil
import subprocess
from pathlib import Path
from typing import Optional, List, Dict

from fastapi import APIRouter, Request, UploadFile, File
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.encoders import jsonable_encoder

from src.database import db
from src import practice as practice_module
from src.kid_app.duration_fmt import (
    pick_seconds,
    total_seconds_of_practice,
    annotate_item,
    annotate_session,
    invoke,
    write_minutes,
)
from src import db_adapter  # Sprint 08: conn.execute → db_adapter.execute (双后端占位符)
from src.lesson_manager import LessonManager
from src.payment import PaymentManager
from src.models import Lesson, LessonStatus, PaymentStatus

lesson_manager = LessonManager(db=db)
payment_manager = PaymentManager(db=db)

router = APIRouter(prefix="/config", tags=["config"])

logger = logging.getLogger(__name__)


# ─── 辅助函数 ───────────────────────────────────────────────────────────────

def _get_categories_with_stats() -> List[Dict]:
    """获取所有大科目，附带小科目数量统计"""
    categories = practice_module.get_categories()
    items = db.get_practice_items(active_only=False, include_archived=True)
    
    for cat in categories:
        cat_items = [i for i in items if i.get('category_id') == cat['id']]
        cat['item_count'] = len(cat_items)
        cat['active_count'] = len([i for i in cat_items if not i.get('is_archived')])
        cat['archived_count'] = len([i for i in cat_items if i.get('is_archived')])
    
    return categories


def _get_items_grouped() -> Dict:
    """获取所有小科目，按状态分组"""
    items = db.get_practice_items(active_only=False, include_archived=True)
    categories = practice_module.get_categories()
    cat_map = {c['id']: c['name'] for c in categories}
    
    result = {
        'categorized': {},  # 按大科目分组
        'uncategorized': [],  # 未归属
        'archived': []  # 已归档
    }
    
    for item in items:
        item['category_name'] = cat_map.get(item.get('category_id'), '')
        
        if item.get('is_archived'):
            result['archived'].append(item)
        elif not item.get('category_id'):
            result['uncategorized'].append(item)
        else:
            cat_id = item['category_id']
            if cat_id not in result['categorized']:
                result['categorized'][cat_id] = {
                    'id': cat_id,
                    'name': cat_map.get(cat_id, ''),
                    'items': []
                }
            result['categorized'][cat_id]['items'].append(item)
    
    return result


# ─── 页面路由 ───────────────────────────────────────────────────────────────

@router.get("", response_class=HTMLResponse)
def config_home():
    """配置主页 - 显示配置模块列表"""
    from src.kid_app.app import render
    return render("config", active_nav="portal")


@router.get("/practice", response_class=HTMLResponse)
def config_practice():
    """练习科目配置页"""
    from src.kid_app.app import render
    
    categories = _get_categories_with_stats()
    items_grouped = _get_items_grouped()
    
    return render(
        "config-practice",
        active_nav="portal",  # sidebar: Portal
        categories=categories,
        items_grouped=items_grouped
    )


@router.get("/lessons", response_class=HTMLResponse)
def config_lessons():
    """课程管理页"""
    from src.kid_app.app import render
    return render("config-lessons", active_nav="portal")


@router.get("/records", response_class=HTMLResponse)
def config_records():
    """练习记录管理页 (DEPRECATED 2026-08-17)

    页面已下线；历史入口统一 302 跳转到 /config/practice-log?tab=stats。
    后端 /api/records/* 全部保留，供旧客户端和外部 (dizical-minip /
    历史 handoff) 继续调用。统计 tab 内容已迁到 practice-log。
    """
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url="/config/practice-log?tab=stats", status_code=302)


@router.get("/praise", response_class=HTMLResponse)
def config_praise():
    """表扬配置页"""
    from src.kid_app.app import render, get_setting
    return render(
        "config-praise",
        active_nav="portal",  # sidebar: Portal (praise 区块)
        pin_locked="true" if get_setting("dad_pin") else "false"
    )


# ─── API: 后端切换 (Sprint 09 PR-A, web-only) ────────────────────────────────
# 作用: web 端配置页记录"当前应该连哪个后端". 存 settings 表:
#   backend_mode = 'cloud' | 'local'
#   dizical_url  = 云端 URL (CloudRun 或自托管) — 仅展示用, 不做连接.
# 说明: 这是配置记录, 不是运行时代理. mac app 的 DIZICAL_URL 切换在 mac 项目里 (不在本仓).

@router.get("/api/backend")
def api_get_backend():
    """读当前后端模式 + 云端 URL (settings 表)."""
    from src.kid_app.app import get_setting
    mode = get_setting("backend_mode") or "local"
    url = get_setting("dizical_url") or ""
    return JSONResponse({"mode": mode, "dizical_url": url})


@router.put("/api/backend")
async def api_set_backend(request: Request):
    """写后端模式 + 云端 URL (settings 表). body: {mode: 'cloud'|'local', dizical_url?: str}."""
    from src.kid_app.app import get_setting, set_setting
    try:
        body = json.loads(await request.body())
    except Exception:
        return JSONResponse({"ok": False, "error": "JSON 解析失败"}, status_code=400)

    mode = body.get("mode", "")
    if mode not in ("cloud", "local"):
        return JSONResponse({"ok": False, "error": "mode 必须是 cloud 或 local"}, status_code=400)

    # PIN 保护 (与 config 页一致)
    stored_pin = get_setting("dad_pin")
    pin = body.get("pin", "")
    if stored_pin and pin != stored_pin:
        return JSONResponse({"ok": False, "error": "PIN 不对哦，再试一次 😊"}, status_code=403)

    set_setting("backend_mode", mode)
    if mode == "cloud":
        url = (body.get("dizical_url") or "").strip()
        if url:
            set_setting("dizical_url", url)
    return JSONResponse({"ok": True, "mode": mode})


# ─── API: 大科目 CRUD ───────────────────────────────────────────────────────

@router.get("/api/practice/categories")
def api_get_categories():
    """获取所有大科目"""
    categories = _get_categories_with_stats()
    return JSONResponse({"categories": categories})


@router.post("/api/practice/categories")
async def api_create_category(request: Request):
    """新增大科目"""
    try:
        body = json.loads(await request.body())
        name = body.get("name", "").strip()
        
        if not name:
            return JSONResponse({"ok": False, "error": "名称不能为空"}, status_code=400)
        
        # 检查重名
        existing = practice_module.get_categories()
        if any(c['name'] == name for c in existing):
            return JSONResponse({"ok": False, "error": f"大科目「{name}」已存在"}, status_code=409)
        
        # 计算sort_order（追加到末尾）
        max_order = max((c['sort_order'] for c in existing), default=0)
        cat_id = practice_module.add_category(name, sort_order=max_order + 1)
        
        return JSONResponse({"ok": True, "id": cat_id, "name": name})
    
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


@router.put("/api/practice/categories/{cat_id}")
async def api_update_category(cat_id: int, request: Request):
    """更新大科目（改名/排序）"""
    try:
        body = json.loads(await request.body())
        name = body.get("name")
        sort_order = body.get("sort_order")
        
        # 验证大科目存在
        categories = practice_module.get_categories()
        target = next((c for c in categories if c['id'] == cat_id), None)
        if not target:
            return JSONResponse({"ok": False, "error": "大科目不存在"}, status_code=404)
        
        # 检查重名（如果改名）
        if name and name != target['name']:
            if any(c['name'] == name for c in categories):
                return JSONResponse({"ok": False, "error": f"大科目「{name}」已存在"}, status_code=409)
        
        # 更新
        practice_module.update_category(
            cat_id,
            name=name or target['name'],
            sort_order=sort_order if sort_order is not None else target['sort_order']
        )
        
        return JSONResponse({"ok": True})
    
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


@router.delete("/api/practice/categories/{cat_id}")
async def api_delete_category(cat_id: int):
    """删除大科目（仅清空归属关系，不删除小科目）"""
    try:
        # 验证大科目存在
        categories = practice_module.get_categories()
        target = next((c for c in categories if c['id'] == cat_id), None)
        if not target:
            return JSONResponse({"ok": False, "error": "大科目不存在"}, status_code=404)
        
        # 清空该大科目下所有小科目的category_id
        items = db.get_practice_items(active_only=False, include_archived=True)
        for item in items:
            if item.get('category_id') == cat_id:
                practice_module.set_item_category(item['name'], None)
        
        # 删除大科目
        practice_module.delete_category(cat_id)
        
        return JSONResponse({"ok": True})
    
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


# ─── API: 大科目排序 ─────────────────────────────────────────────────────────

@router.put("/api/practice/categories/order")
async def api_reorder_categories(request: Request):
    """批量更新大科目排序"""
    try:
        body = json.loads(await request.body())
        order = body.get("order", [])  # [{id: 1, sort_order: 1}, ...]
        
        if not order:
            return JSONResponse({"ok": False, "error": "排序数据为空"}, status_code=400)
        
        # 验证所有ID存在
        categories = practice_module.get_categories()
        cat_ids = {c['id'] for c in categories}
        for item in order:
            if item['id'] not in cat_ids:
                return JSONResponse({"ok": False, "error": f"大科目ID {item['id']} 不存在"}, status_code=400)
        
        # 更新排序
        for item in order:
            cat = next(c for c in categories if c['id'] == item['id'])
            practice_module.update_category(item['id'], cat['name'], sort_order=item['sort_order'])
        
        return JSONResponse({"ok": True})
    
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


# ─── API: 练习周期 CRUD & 环节历史 ──────────────────────────────────────────

@router.get("/api/practice/cycles")
def api_get_practice_cycles():
    """列出所有练习周期（最新/当前周期在前）。"""
    cycles = db.list_practice_cycles()
    current_id = cycles[0]["id"] if cycles else None
    return JSONResponse(jsonable_encoder({
        "ok": True,
        "current_cycle_id": current_id,
        "cycles": cycles,
    }))


@router.post("/api/practice/cycles")
async def api_create_practice_cycle(request: Request):
    """开启新的练习周期，默认复制上一周期全部科目的 session 组合。"""
    from src.kid_app.auth import get_current_user
    user = await get_current_user(request)
    if not user:
        return JSONResponse({"ok": False, "error": "未登录"}, status_code=401)
    if user.get("role") != "dad":
        return JSONResponse({"ok": False, "error": "权限不足"}, status_code=403)

    import datetime as dt
    try:
        raw_body = await request.body()
        body = json.loads(raw_body) if raw_body else {}
        if not isinstance(body, dict):
            return JSONResponse({"ok": False, "error": "请求必须是 JSON 对象"}, status_code=400)

        name = (body.get("name") or "").strip()
        if len(name) > 100:
            return JSONResponse({"ok": False, "error": "周期名称不能超过 100 字"}, status_code=400)

        stage_order_raw = body.get("stage_order")
        stage_order = None
        if stage_order_raw not in (None, ""):
            try:
                stage_order = int(stage_order_raw)
            except (TypeError, ValueError):
                return JSONResponse({"ok": False, "error": "期数必须是整数"}, status_code=400)

        def _parse_opt_date(val, label: str):
            if val in (None, ""):
                return None
            try:
                return dt.date.fromisoformat(str(val)[:10]).isoformat()
            except ValueError:
                raise ValueError(f"{label} 格式应为 YYYY-MM-DD")

        try:
            lesson_date = _parse_opt_date(body.get("lesson_date"), "lesson_date")
            start_date = _parse_opt_date(body.get("start_date"), "start_date")
            end_date = _parse_opt_date(body.get("end_date"), "end_date")
        except ValueError as e:
            return JSONResponse({"ok": False, "error": str(e)}, status_code=400)

        copy_from_raw = body.get("copy_from_cycle_id")
        copy_from_cycle_id = None
        if copy_from_raw not in (None, ""):
            try:
                copy_from_cycle_id = int(copy_from_raw)
            except (TypeError, ValueError):
                return JSONResponse({"ok": False, "error": "copy_from_cycle_id 必须是整数"}, status_code=400)

        try:
            created = db.create_practice_cycle(
                name=name or None,
                stage_order=stage_order,
                lesson_date=lesson_date,
                start_date=start_date,
                end_date=end_date,
                source="manual",
                copy_from_cycle_id=copy_from_cycle_id,
            )
        except LookupError as e:
            return JSONResponse({"ok": False, "error": str(e)}, status_code=404)
        except ValueError as e:
            return JSONResponse({"ok": False, "error": str(e)}, status_code=409)

        materialized = created.get("materialized") or []
        library_errors: List[str] = []
        if materialized:
            from src.practice_session_library import sync_from_content_options
            for item_id, sessions in materialized:
                try:
                    sync_from_content_options(int(item_id), sessions, source="config")
                except Exception as err:
                    logger.warning("复制周期后同步备选库失败 item_id=%s: %s", item_id, err)
                    library_errors.append(str(err))

        payload = {
            "ok": True,
            "cycle": created["cycle"],
            "copied_items": created["copied_items"],
            "library_sync_ok": not library_errors,
        }
        if library_errors:
            payload["library_sync_error"] = "; ".join(library_errors)
        return JSONResponse(jsonable_encoder(payload))
    except json.JSONDecodeError:
        return JSONResponse({"ok": False, "error": "JSON 解析失败"}, status_code=400)
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


# ─── API: 小科目 CRUD ───────────────────────────────────────────────────────

@router.get("/api/practice/items")
def api_get_items(include_archived: bool = True, cycle_id: Optional[int] = None):
    """获取所有小科目。传 cycle_id 时返回该历史/指定周期的 session 组合快照。"""
    items = db.get_practice_items(active_only=False, include_archived=include_archived)
    categories = practice_module.get_categories()
    cat_map = {c['id']: c['name'] for c in categories}

    try:
        current_cycle = db.get_current_practice_cycle()
    except Exception:
        current_cycle = None
    try:
        history_counts = db.get_item_history_counts()
    except Exception:
        history_counts = {}
    try:
        from src.practice_session_library import get_library_counts_by_item
        lib_counts = get_library_counts_by_item()
    except Exception:
        lib_counts = {}

    if cycle_id is not None:
        target_cycle = db.get_practice_cycle_by_id(cycle_id)
        if not target_cycle:
            return JSONResponse({"ok": False, "error": "练习周期不存在"}, status_code=404)
        snap_map = db.get_cycle_sessions_map(cycle_id)
        for item in items:
            item['category_name'] = cat_map.get(item.get('category_id'), '')
            snap = snap_map.get(item['item_id'])
            sessions = snap['sessions'] if snap is not None else []
            item['sessions'] = sessions
            item['session_source'] = snap['source'] if snap is not None else None
            item['content_options'] = practice_module.serialize_practice_sessions(sessions)
            item['history_count'] = history_counts.get(item['item_id'], 0)
            counts = lib_counts.get(int(item['item_id']))
            item['library_count'] = counts['total_count'] if counts is not None else len(sessions)
        return JSONResponse(jsonable_encoder({
            "items": items,
            "cycle": target_cycle,
            "current_cycle_id": current_cycle["id"] if current_cycle else None,
            "is_current_cycle": bool(target_cycle.get("is_current")),
        }))

    for item in items:
        item['category_name'] = cat_map.get(item.get('category_id'), '')
        item['sessions'] = practice_module.parse_practice_sessions(item.get('content_options'))
        item['history_count'] = history_counts.get(item['item_id'], 0)
        counts = lib_counts.get(int(item['item_id']))
        item['library_count'] = counts['total_count'] if counts is not None else len(item['sessions'])

    return JSONResponse(jsonable_encoder({
        "items": items,
        "cycle": current_cycle,
        "current_cycle_id": current_cycle["id"] if current_cycle else None,
        "is_current_cycle": True,
    }))


@router.get("/api/practice/items/{item_id}/session-history")
def api_get_item_session_history(item_id: int):
    """查询单个小科目在所有练习周期的 session 组合历史（最新周期在前）。"""
    items = db.get_practice_items(active_only=False, include_archived=True)
    target = next((i for i in items if i["item_id"] == item_id), None)
    if not target:
        return JSONResponse({"ok": False, "error": "小科目不存在"}, status_code=404)
    current_cycle = db.get_current_practice_cycle()
    history = db.get_item_session_history(item_id)
    return JSONResponse(jsonable_encoder({
        "ok": True,
        "item_id": item_id,
        "item_name": target["name"],
        "current_cycle_id": current_cycle["id"] if current_cycle else None,
        "history": history,
    }))


@router.post("/api/practice/items")
async def api_create_item(request: Request):
    """新增小科目"""
    try:
        body = json.loads(await request.body())
        name = body.get("name", "").strip()
        category_id = body.get("category_id")
        
        if not name:
            return JSONResponse({"ok": False, "error": "名称不能为空"}, status_code=400)
        
        # 检查重名
        existing = db.get_practice_items(active_only=False, include_archived=True)
        if any(i['name'] == name for i in existing):
            return JSONResponse({"ok": False, "error": f"小科目「{name}」已存在"}, status_code=409)
        
        # 新增
        item_id = db.add_practice_item(name, category_id=category_id)
        
        return JSONResponse({"ok": True, "item_id": item_id, "name": name})
    
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


@router.put("/api/practice/items/{item_id}/rename")
async def api_rename_item(item_id: int, request: Request):
    """重命名小科目"""
    try:
        body = json.loads(await request.body())
        new_name = body.get("name", "").strip()
        
        if not new_name:
            return JSONResponse({"ok": False, "error": "名称不能为空"}, status_code=400)
        
        # 验证小科目存在
        items = db.get_practice_items(active_only=False, include_archived=True)
        target = next((i for i in items if i['item_id'] == item_id), None)
        if not target:
            return JSONResponse({"ok": False, "error": "小科目不存在"}, status_code=404)
        
        # 检查重名
        if any(i['name'] == new_name and i['item_id'] != item_id for i in items):
            return JSONResponse({"ok": False, "error": f"小科目「{new_name}」已存在"}, status_code=409)
        
        # 更新
        db.update_practice_item_name(item_id, new_name)
        
        return JSONResponse({"ok": True})
    
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


@router.delete("/api/practice/items/{item_id}")
async def api_delete_item(item_id: int):
    """删除小科目"""
    try:
        # 验证小科目存在
        items = db.get_practice_items(active_only=False, include_archived=True)
        target = next((i for i in items if i['item_id'] == item_id), None)
        if not target:
            return JSONResponse({"ok": False, "error": "小科目不存在"}, status_code=404)
        
        # 删除
        db.delete_practice_item(item_id)
        try:
            from src.practice_session_library import cleanup_item_library
            cleanup_item_library(item_id)
        except Exception as _lib_err:
            logger.warning("清理备选库失败 item_id=%s: %s", item_id, _lib_err)

        return JSONResponse({"ok": True})
    
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


@router.put("/api/practice/items/{item_id}/content-options")
async def api_update_item_content_options(item_id: int, request: Request):
    """更新小科目的练习内容预置选项。

    接受:
    - sessions: [{name, bpm, note, requirement}]（结构化预置练习环节）
    - content_options: "第一分句,第二分句" 或 "第一分句\\n第二分句"
    - content_options: ["第一分句", "第二分句"]
    结构化 sessions 落库为 JSON 字符串；纯文本仍落逗号分隔字符串。
    空 = 练习页用全局默认。
    """
    try:
        body = json.loads(await request.body())
        raw_sessions = body.get("sessions")

        if raw_sessions is not None:
            if not isinstance(raw_sessions, list):
                return JSONResponse({"ok": False, "error": "sessions 必须是数组"}, status_code=400)
            normalized = []
            for raw_session in raw_sessions:
                raw_bpm = raw_session.get("bpm") if isinstance(raw_session, dict) else None
                if raw_bpm not in (None, ""):
                    try:
                        bpm_int = int(raw_bpm)
                    except (TypeError, ValueError):
                        bpm_int = None
                    if bpm_int is None or not (40 <= bpm_int <= 200):
                        name = str(raw_session.get("name") or raw_session.get("label") or "").strip()
                        return JSONResponse(
                            {"ok": False, "error": f"环节「{name or '未命名'}」速度需在 40–200 之间"},
                            status_code=400,
                        )
                session = practice_module.parse_practice_sessions([raw_session])
                if not session:
                    continue
                session = session[0]
                if not session["name"]:
                    return JSONResponse({"ok": False, "error": "环节名称不能为空"}, status_code=400)
                if len(session["name"]) > 50:
                    return JSONResponse(
                        {"ok": False, "error": f"环节名称「{session['name'][:12]}…」超过 50 字"},
                        status_code=400,
                    )
                if session.get("bpm") is not None and not (40 <= int(session["bpm"]) <= 200):
                    return JSONResponse(
                        {"ok": False, "error": f"环节「{session['name']}」速度需在 40–200 之间"},
                        status_code=400,
                    )
                if len(session.get("requirement") or "") > 200:
                    return JSONResponse(
                        {"ok": False, "error": f"环节「{session['name']}」要求超过 200 字"},
                        status_code=400,
                    )
                normalized.append(session)

            if len(normalized) > 20:
                return JSONResponse({"ok": False, "error": "最多 20 个环节"}, status_code=400)
            if raw_sessions and not normalized:
                return JSONResponse({"ok": False, "error": "环节名称不能为空"}, status_code=400)

            content_options = practice_module.serialize_practice_sessions(normalized)
            names = practice_module.session_names(content_options)
        else:
            raw = body.get("content_options", "")

            if isinstance(raw, list):
                raw_parts = [str(x).strip() for x in raw if str(x).strip()]
            else:
                text = str(raw or "").replace("，", ",").replace("\r", "")
                raw_parts = []
                for line in text.split("\n"):
                    for p in line.split(","):
                        p = p.strip()
                        if p:
                            raw_parts.append(p)

            # 去重保序 + 单条长度保护
            seen = set()
            parts = []
            for p in raw_parts:
                if p in seen:
                    continue
                if len(p) > 50:
                    return JSONResponse(
                        {"ok": False, "error": f"选项「{p[:12]}…」超过 50 字"},
                        status_code=400,
                    )
                seen.add(p)
                parts.append(p)

            if len(parts) > 20:
                return JSONResponse({"ok": False, "error": "最多 20 个选项"}, status_code=400)

            content_options = ",".join(parts)
            names = parts

        items = db.get_practice_items(active_only=False, include_archived=True)
        target = next((i for i in items if i["item_id"] == item_id), None)
        if not target:
            return JSONResponse({"ok": False, "error": "小科目不存在"}, status_code=404)

        cycle_id_raw = body.get("cycle_id")
        cycle_id = None
        if cycle_id_raw not in (None, ""):
            try:
                cycle_id = int(cycle_id_raw)
            except (TypeError, ValueError):
                return JSONResponse({"ok": False, "error": "cycle_id 必须是整数"}, status_code=400)

        try:
            prev_content_options = target.get("content_options")
            saved = db.save_item_sessions_for_cycle(
                item_id,
                content_options,
                cycle_id=cycle_id,
                source="manual",
            )
        except LookupError as e:
            return JSONResponse({"ok": False, "error": str(e)}, status_code=404)

        # 备选库跟随「当前周期」的环节集合：只有当前周期被改动才同步，
        # 改历史周期不动备选库（备选库镜像的是 content_options）。
        if saved.get("is_current"):
            parsed_sessions = practice_module.parse_practice_sessions(content_options)
            try:
                from src.practice_session_library import sync_from_content_options
                sync_from_content_options(
                    item_id,
                    parsed_sessions,
                    previous_content_options=prev_content_options,
                )
            except Exception as _lib_err:
                logger.warning("被动同步备选库失败 item_id=%s: %s", item_id, _lib_err)

        return JSONResponse({
            "ok": True,
            "content_options": content_options,
            "options": names,
            "sessions": practice_module.parse_practice_sessions(content_options),
            "cycle_id": saved["cycle_id"],
            "is_current_cycle": saved["is_current"],
        })

    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


# ─── API: 归属关系 ───────────────────────────────────────────────────────────

@router.put("/api/practice/items/{item_id}/category")
async def api_set_item_category(item_id: int, request: Request):
    """设置小科目的归属大科目"""
    try:
        body = json.loads(await request.body())
        category_id = body.get("category_id")  # None表示取消归属
        
        # 验证小科目存在
        items = db.get_practice_items(active_only=False, include_archived=True)
        target = next((i for i in items if i['item_id'] == item_id), None)
        if not target:
            return JSONResponse({"ok": False, "error": "小科目不存在"}, status_code=404)
        
        # 验证大科目存在（如果设置了category_id）
        if category_id is not None:
            categories = practice_module.get_categories()
            if not any(c['id'] == category_id for c in categories):
                return JSONResponse({"ok": False, "error": "大科目不存在"}, status_code=404)
        
        # 更新归属
        practice_module.set_item_category(target['name'], category_id)
        
        return JSONResponse({"ok": True})
    
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


# ─── API: 归档管理 ───────────────────────────────────────────────────────────

@router.post("/api/practice/items/{item_id}/archive")
async def api_archive_item(item_id: int):
    """归档小科目"""
    try:
        # 验证小科目存在
        items = db.get_practice_items(active_only=False, include_archived=True)
        target = next((i for i in items if i['item_id'] == item_id), None)
        if not target:
            return JSONResponse({"ok": False, "error": "小科目不存在"}, status_code=404)
        
        if target.get('is_archived'):
            return JSONResponse({"ok": False, "error": "小科目已归档"}, status_code=409)
        
        # 归档
        db.archive_practice_item(item_id)
        
        return JSONResponse({"ok": True})
    
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


@router.post("/api/practice/items/{item_id}/unarchive")
async def api_unarchive_item(item_id: int):
    """取消归档"""
    try:
        # 验证小科目存在
        items = db.get_practice_items(active_only=False, include_archived=True)
        target = next((i for i in items if i['item_id'] == item_id), None)
        if not target:
            return JSONResponse({"ok": False, "error": "小科目不存在"}, status_code=404)
        
        if not target.get('is_archived'):
            return JSONResponse({"ok": False, "error": "小科目未归档"}, status_code=409)
        
        # 取消归档
        db.unarchive_practice_item(item_id)

        return JSONResponse({"ok": True})

    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


# ─── API: 练习记录 ───────────────────────────────────────────────────────────

@router.get("/api/records/stats")
def api_records_stats():
    """本周+本月练习统计"""
    import datetime as dt
    today = dt.date.today()
    week_start = today - dt.timedelta(days=today.weekday())
    week_practices = db.get_daily_practices_in_range(week_start, today)
    week_mins = sum(p.get('total_minutes', 0) for p in week_practices)
    week_days = sum(1 for p in week_practices if p.get('total_minutes', 0) > 0)
    month_start = dt.date(today.year, today.month, 1)
    month_practices = db.get_daily_practices_in_range(month_start, today)
    month_mins = sum(p.get('total_minutes', 0) for p in month_practices)
    month_days = sum(1 for p in month_practices if p.get('total_minutes', 0) > 0)
    week_secs = sum(total_seconds_of_practice(p) for p in week_practices)
    month_secs = sum(total_seconds_of_practice(p) for p in month_practices)
    return JSONResponse({
        "week": {"minutes": week_mins, "seconds": week_secs, "days": week_days, "start": week_start.isoformat(), "end": today.isoformat()},
        "month": {"minutes": month_mins, "seconds": month_secs, "days": month_days, "start": month_start.isoformat()}
    })


@router.get("/api/records")
def api_get_records(year: int, month: int):
    """获取指定月份的练习日历数据（每天是否有练习）"""
    import datetime as dt
    start = dt.date(year, month, 1)
    if month == 12:
        end = dt.date(year + 1, 1, 1) - dt.timedelta(days=1)
    else:
        end = dt.date(year, month + 1, 1) - dt.timedelta(days=1)
    practices = db.get_daily_practices_in_range(start, end)
    result = {}
    for p in practices:
        raw = p['date']
        # DatetimeSafeDictCursor returns ISO str (e.g. '2026-08-28 00:00:00'); legacy/datetime path returns date/datetime object
        # Truncate to YYYY-MM-DD for stable dict key (热力图按天聚合)
        if hasattr(raw, 'isoformat'):
            d_key = raw.isoformat()[:10]
        else:
            d_key = str(raw)[:10]
        items_raw = p.get('items', '')
        if isinstance(items_raw, str):
            try:
                items_raw = json.loads(items_raw)
            except Exception:
                items_raw = []
        result[d_key] = {
            'total_minutes': p.get('total_minutes', 0),
            'total_seconds': total_seconds_of_practice({**p, 'items': items_raw}),
            'item_count': len(items_raw) if items_raw else 0,
            'practiced': p.get('practiced', 'Y')
        }
    return JSONResponse(result)


@router.get("/api/records/{date_str}")
def api_get_record(date_str: str):
    """获取某天的练习记录"""
    import datetime as dt
    try:
        date = dt.date.fromisoformat(date_str)
    except ValueError:
        return JSONResponse({"ok": False, "error": "日期格式错误"}, status_code=400)

    record = db.get_daily_practice(date)
    if not record:
        return JSONResponse({"ok": False, "error": "当天无记录"}, status_code=404)

    items_raw = record.get('items', '')
    if isinstance(items_raw, str):
        try:
            items_raw = json.loads(items_raw)
        except Exception:
            items_raw = []

    # 兜底: 老数据 / 仅带 item_id 的记录, 用 ID 反查 name 补到 item 字段
    # (改 7-27: 之前只补 item_id, 不补 item 名称 → 首页柱状图 item.name 空白)
    all_items_by_id = {i['item_id']: i['name'] for i in db.get_practice_items(active_only=True)}
    all_items_by_name = {v: k for k, v in all_items_by_id.items()}
    for item in items_raw:
        # (a) 新老数据双向兜底
        if not item.get('item') and item.get('item_id') and item['item_id'] in all_items_by_id:
            item['item'] = all_items_by_id[item['item_id']]
        if item.get('item_id') is None and item.get('item') in all_items_by_name:
            item['item_id'] = all_items_by_name[item['item']]

    sessions = []
    for s in db.get_practice_sessions(date):
        row = annotate_session(dict(s))
        row["reps"] = row.get("reps")
        sessions.append(row)

    items_out = [annotate_item(it) if isinstance(it, dict) else it for it in (items_raw or [])]
    if any(isinstance(it, dict) for it in items_out):
        total_seconds = sum(it.get("seconds", 0) for it in items_out if isinstance(it, dict))
    else:
        total_seconds = pick_seconds(record.get('total_seconds'), record.get('total_minutes', 0))

    return JSONResponse({
        "date": date_str,
        "total_minutes": record.get('total_minutes', 0),
        "total_seconds": total_seconds,
        "items": items_out,
        "log": record.get('log', ''),
        "practiced": record.get('practiced', 'Y'),
        "sessions": sessions,
    })


@router.post("/api/records")
async def api_save_record(request: Request):
    """新增/覆盖练习记录

    改 7-27: 有 tempo_note/tempo_bpm/content 字段时走 save_practice_session_and_daily_summary
    (dizical PR #170/#172 对应, 配套 mp PR#24 session-panel)
    """
    try:
        body = json.loads(await request.body())
        date_str = body.get('date')
        items = body.get('items', [])
        total_minutes = body.get('total_minutes', 0)
        log = body.get('log', '')
        practiced = body.get('practiced', 'Y')

        if not date_str:
            return JSONResponse({"ok": False, "error": "日期不能为空"}, status_code=400)

        import datetime as dt
        date = dt.date.fromisoformat(date_str)

        # F6: 分钟与 /api/log 同口径 —— 带了秒时分钟 = ceil(秒/60)（write_minutes），
        # 客户端传来的 minutes 只当"没带秒"时的兜底。同一次练习两入口写出的分钟必须一致。
        # 秒缺省 = 该条 minutes*60。合计由服务端相加，不采用前端传来的 total_seconds。
        normalized = []
        for raw in items:
            it = dict(raw)
            mins_in = int(it.get('minutes') or 0)
            if it.get('seconds') is None:
                it['seconds'] = mins_in * 60
            else:
                try:
                    it['seconds'] = int(it['seconds'])
                except (TypeError, ValueError):
                    return JSONResponse({"ok": False, "error": "seconds 必须是整数"}, status_code=400)
            if it['seconds'] < 0 or it['seconds'] > 86400:
                return JSONResponse({"ok": False, "error": "seconds 必须在 0-86400"}, status_code=400)
            it['minutes'] = write_minutes(mins_in, it.get('seconds'))
            normalized.append(it)
        total_seconds = sum(int(it.get('seconds') or 0) for it in normalized)
        # F6: items 非空时合计一律取**派生和**（与 /api/log 落库口径一致；同时挡住
        # save_daily_practice 的新建当天路径把客户端错值直接写库 —— database.py:1051）
        total_minutes = (sum(int(it.get('minutes') or 0) for it in normalized)
                         if normalized else total_minutes)

        # 7-27: session 细节分支 (tempo_note/tempo_bpm/content 三个字段都在 → 走整事务)
        has_session_detail = all(k in body for k in ("tempo_note", "tempo_bpm", "content"))
        if has_session_detail and normalized:
            tempo_note = body.get("tempo_note", "♪")
            tempo_bpm = int(body.get("tempo_bpm", 80))
            content = body.get("content", "")
            content_source = body.get("content_source", "manual")
            item_name = normalized[0].get("item", "")
            item_id = int(normalized[0].get("item_id", 0))
            minutes = normalized[0].get("minutes", 0)
            item_seconds = int(normalized[0].get("seconds") or 0)
            reps = body.get("reps") if "reps" in body else normalized[0].get("reps")
            try:
                s = invoke(
                    db.save_practice_session_and_daily_summary,
                    date, item_name, item_id, minutes,
                    tempo_note, tempo_bpm, content, content_source,
                    practice_at=None, is_extra=False, reps=reps,
                    seconds=item_seconds,
                )
                daily = db.get_daily_practice(date)
                return JSONResponse({
                    "ok": True,
                    "total": daily.get("total_minutes", minutes) if daily else minutes,
                    "total_seconds": total_seconds_of_practice(daily) if daily else item_seconds,
                    "session": s,
                })
            except ValueError as e:
                return JSONResponse({"ok": False, "error": str(e)}, status_code=400)

        # 旧路径 (无 session 字段)。items 上的 seconds 由存储层累加，不传前端合计。
        db.save_daily_practice(
            date=date,
            items=normalized,
            total_minutes=total_minutes,
            log=log,
            practiced=practiced,
            channel='web',
            method='config-records'
        )
        return JSONResponse({"ok": True, "total_seconds": total_seconds})

    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


@router.delete("/api/records/{date_str}")
async def api_delete_record(date_str: str):
    """清空某天练习记录（不物理删除，只清零）"""
    try:
        import datetime as dt
        date = dt.date.fromisoformat(date_str)
        db.save_daily_practice(
            date=date,
            items=[],
            total_minutes=0,
            log='',
            practiced='N',
            channel='web',
            method='config-records-delete'
        )
        return JSONResponse({"ok": True})
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


# ─── API: 课程管理 ───────────────────────────────────────────────────────────

@router.get("/api/lessons")
async def api_lessons(year: int, month: int):
    """获取指定月份的课程列表"""
    try:
        lessons = lesson_manager.get_lessons(year, month)
        return {
            "ok": True,
            "lessons": [
                {
                    "date": l.date.isoformat(),
                    "time": l.time.strftime("%H:%M"),
                    "status": l.status.value,
                    "fee": l.fee,
                    "fee_paid": l.fee_paid,
                    "notes": l.notes,
                }
                for l in lessons
            ]
        }
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


@router.post("/api/lessons")
async def api_add_lesson(request: Request, date: str = ""):
    """添加课程. 兼容两种调用: query (?date=YYYY-MM-DD) 或 JSON body ({\"date\": \"...\"})."""
    try:
        import datetime as dt
        if not date:
            try:
                body = json.loads(await request.body())
                date = body.get('date', '')
            except Exception:
                pass
        if not date:
            return JSONResponse({"ok": False, "error": "缺少 date 参数"}, status_code=400)
        lesson_date = dt.date.fromisoformat(date)
        lesson = lesson_manager.add_lesson(lesson_date)
        return JSONResponse({"ok": True, "lesson": {
            "date": lesson.date.isoformat(),
            "time": lesson.time.strftime("%H:%M"),
            "status": lesson.status.value,
            "fee": lesson.fee,
        }})
    except ValueError as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=400)
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


@router.post("/api/lessons/cancel")
async def api_cancel_lesson(request: Request, date: str = ""):
    """取消课程. 兼容两种调用: query (?date=YYYY-MM-DD) 或 JSON body ({"date": "..."})."""
    try:
        import datetime as dt
        if not date:
            try:
                body = json.loads(await request.body())
                date = body.get('date', '')
            except Exception:
                pass
        if not date:
            return JSONResponse({"ok": False, "error": "缺少 date 参数"}, status_code=400)
        lesson_date = dt.date.fromisoformat(date)
        success = lesson_manager.cancel_lesson(lesson_date)
        return JSONResponse({"ok": success})
    except ValueError as e:
        return JSONResponse({"ok": False, "error": f"日期格式错误: {e}"}, status_code=400)
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


@router.post("/api/lessons/confirm")
async def api_confirm_lesson(request: Request, date: str = ""):
    """确认上课. 兼容两种调用: query (?date=YYYY-MM-DD) 或 JSON body ({\"date\": \"...\"})."""
    try:
        import datetime as dt
        if not date:
            try:
                body = json.loads(await request.body())
                date = body.get('date', '')
            except Exception:
                pass
        if not date:
            return JSONResponse({"ok": False, "error": "缺少 date 参数"}, status_code=400)
        lesson_date = dt.date.fromisoformat(date)
        lesson = lesson_manager.confirm_attendance(lesson_date)
        if lesson:
            return JSONResponse({"ok": True, "lesson": {
                "date": lesson.date.isoformat(),
                "status": lesson.status.value,
            }})
        return JSONResponse({"ok": False, "error": "未找到课程"}, status_code=404)
    except ValueError as e:
        return JSONResponse({"ok": False, "error": f"日期格式错误: {e}"}, status_code=400)
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


@router.post("/api/lessons/reschedule")
async def api_reschedule_lesson(from_date: str, to_date: str):
    """调课"""
    try:
        import datetime as dt
        fd = dt.date.fromisoformat(from_date)
        td = dt.date.fromisoformat(to_date)
        lesson = lesson_manager.reschedule_lesson(fd, td)
        return JSONResponse({"ok": True, "lesson": {
            "date": lesson.date.isoformat(),
            "time": lesson.time.strftime("%H:%M"),
        }})
    except ValueError as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=400)
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


@router.post("/api/lessons/generate")
async def api_generate_lessons(year: int, month: int, overwrite: bool = False):
    """生成月度课程计划"""
    try:
        plan = lesson_manager.generate_monthly_lessons(year, month, overwrite=overwrite)
        lessons = lesson_manager.get_lessons(year, month)
        return JSONResponse({"ok": True, "total_lessons": plan.total_lessons, "holiday_conflicts": plan.holiday_conflicts, "lessons": [
            {"date": l.date.isoformat(), "time": l.time.strftime("%H:%M"), "status": l.status.value}
            for l in lessons
        ]})
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


@router.get("/api/lessons/stats")
async def api_lesson_stats(year: int, month: int):
    """课程统计"""
    try:
        lessons = lesson_manager.get_lessons(year, month)
        ps = payment_manager.get_monthly_payment_status(year, month)
        arranged = len([l for l in lessons if l.status == LessonStatus.SCHEDULED])
        attended = len([l for l in lessons if l.status == LessonStatus.ATTENDED])
        cancelled = len([l for l in lessons if l.status == LessonStatus.CANCELLED])
        total_fee = sum(l.fee for l in lessons if l.status != LessonStatus.CANCELLED)
        paid_fee = sum(l.fee for l in lessons if l.fee_paid and l.status != LessonStatus.CANCELLED)
        return JSONResponse({
            "ok": True,
            "arranged": arranged,
            "attended": attended,
            "cancelled": cancelled,
            "total_fee": total_fee,
            "paid_fee": paid_fee,
            "balance": total_fee - paid_fee,
            "last_lesson_date": str(ps.last_lesson_date) if ps.last_lesson_date else None,
        })
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


@router.post("/api/lessons/fee-paid")
async def api_mark_fee_paid(date: str, paid: bool = True):
    """标记学费已缴"""
    try:
        import datetime as dt
        lesson_date = dt.date.fromisoformat(date)
        lesson = lesson_manager.mark_fee_paid(lesson_date, paid)
        return JSONResponse({"ok": True, "fee_paid": lesson.fee_paid if lesson else False})
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


# ─── API: 练习统计（已移到上方 /api/records/stats） ────────────────────────────


# ── 练习记录管理 API ─────────────────────────────────────────────────────────

@router.get("/practice-log", response_class=HTMLResponse)
def config_practice_log():
    """练习记录管理页面"""
    from src.kid_app.app import render
    return render("config-practice-log", active_nav="portal")


@router.get("/api/practice-week")
def api_practice_week(date_str: Optional[str] = None):
    """本周练习数据（汇总 + 每天明细）"""
    import datetime as dt
    if date_str:
        anchor = dt.date.fromisoformat(date_str)
    else:
        anchor = dt.date.today()
    week_start = practice_module.get_week_start(anchor)
    summary = practice_module.get_week_summary(week_start)
    days = practice_module.get_week_days(week_start)

    # 序列化 date 对象
    days_serialized = {}
    for key, day in days.items():
        days_serialized[key] = {
            **day,
            "date": day["date"].isoformat() if hasattr(day["date"], "isoformat") else str(day["date"]),
        }

    return JSONResponse({
        "week_start": week_start.isoformat(),
        "week_end": summary["week_end"].isoformat(),
        "total_minutes": summary["total_minutes"],
        "total_seconds": summary.get("total_seconds", pick_seconds(None, summary["total_minutes"])),
        "practice_days": summary["practice_days"],
        "item_totals": summary["item_totals"],
        "item_seconds": summary.get("item_seconds", {}),
        "assignment": _serialize_assignment(summary["assignment"]),
        "days": days_serialized,
    })


def _format_stage_duration(sec: int) -> str:
    n = int(sec or 0)
    if n <= 0:
        return "0秒"
    hours, rem = divmod(n, 3600)
    minutes, seconds = divmod(rem, 60)
    parts = []
    if hours > 0:
        parts.append(f"{hours}小时")
    if minutes > 0:
        parts.append(f"{minutes}分")
    if seconds > 0 or not parts:
        parts.append(f"{seconds}秒")
    return "".join(parts)


@router.get("/api/assignments")
def api_get_assignments(weeks: int = 8, item: Optional[str] = None):
    """查询历史老师要求"""
    import datetime as dt
    assignments = practice_module.query_assignments(weeks=weeks)

    # 建立科目映射表（补齐老记录缺失的 item_id，支持名称与 id 双向匹配）
    items_meta = db.get_practice_items(active_only=False, include_archived=True)
    name_to_id = {it["name"]: it["item_id"] for it in items_meta}
    sessions_by_id = {
        it["item_id"]: practice_module.parse_practice_sessions(it.get("content_options"))
        for it in items_meta
    }
    sessions_by_name = {
        it["name"]: sessions_by_id.get(it["item_id"], [])
        for it in items_meta
    }
    target_ids = set()
    target_names = set()
    primary_item_id = None
    if item:
        item_str = str(item).strip()
        for it in items_meta:
            if item_str == str(it["item_id"]) or (item_str and item_str in it["name"]):
                target_ids.add(it["item_id"])
                target_names.add(it["name"])
                if primary_item_id is None:
                    primary_item_id = it["item_id"]
        if not target_names and item_str:
            target_names.add(item_str)

    result = []
    for a in assignments:
        entry = {
            "lesson_date": a["lesson_date"].isoformat() if hasattr(a["lesson_date"], "isoformat") else str(a["lesson_date"]),
            "items": a["items"],
            "notes": a.get("notes", ""),
            "images": a.get("images", []),
            "videos": a.get("videos", []),
            "stage_order": a.get("stage_order"),
            "stage_start": a["stage_start"].isoformat() if hasattr(a.get("stage_start"), "isoformat") else a.get("stage_start"),
            "stage_end": a["stage_end"].isoformat() if hasattr(a.get("stage_end"), "isoformat") else a.get("stage_end"),
        }
        for it in entry["items"]:
            if it.get("item_id") is None and it.get("item") in name_to_id:
                it["item_id"] = name_to_id[it.get("item")]
            it["sessions"] = it.get("sessions") if isinstance(it.get("sessions"), list) else []

        if item:
            matched = []
            for it in entry["items"]:
                it_id = it.get("item_id")
                it_name = it.get("item", "")
                if (it_id and it_id in target_ids) or any(tn in it_name for tn in target_names):
                    matched.append(it)
            if not matched:
                continue
            entry["items"] = matched

            # 计算本 stage 目标科目的累计练习时长
            stage_sec = 0
            s_start = a.get("stage_start")
            s_end = a.get("stage_end")
            if s_start and s_end:
                try:
                    d_start = s_start if isinstance(s_start, dt.date) else dt.date.fromisoformat(str(s_start))
                    d_end = s_end if isinstance(s_end, dt.date) else dt.date.fromisoformat(str(s_end))
                    practices = db.get_daily_practices_in_range(d_start, d_end)
                    for p in practices:
                        raw_items = p.get("items", [])
                        # MySQL 这条读路径不解析 JSON，items 是字符串。在端点里解析，不改 DAL。
                        if isinstance(raw_items, str):
                            try:
                                raw_items = json.loads(raw_items) if raw_items else []
                            except (TypeError, ValueError):
                                raw_items = []
                        if not isinstance(raw_items, list):
                            continue
                        for p_it in raw_items:
                            if not isinstance(p_it, dict):
                                continue
                            p_id = p_it.get("item_id")
                            p_name = p_it.get("item") or p_it.get("name") or ""
                            if (p_id and p_id in target_ids) or (p_name and p_name in target_names):
                                stage_sec += pick_seconds(p_it.get("seconds"), p_it.get("minutes"))
                except Exception:
                    logger.exception("stage duration failed for %s", item)
            entry["total_seconds_per_stage"] = stage_sec
            entry["stage_duration_text"] = _format_stage_duration(stage_sec)
            matched_item_id = matched[0].get("item_id") if matched else None
            entry["target_item_id"] = matched_item_id or primary_item_id

        result.append(entry)
    # 最新课在前
    result.sort(key=lambda x: x["lesson_date"], reverse=True)
    # 环节回落只给「每科最新一条」：历史作业当时没存 sessions 就保持空，
    # 不把今天配置的环节/速度倒灌进两周前的老师要求卡。
    seen_items = set()
    for entry in result:
        for it in entry["items"]:
            key = it.get("item_id")
            if key is None:
                key = it.get("item")
            if it.get("sessions"):
                seen_items.add(key)
                continue
            if key in seen_items:
                continue
            it["sessions"] = sessions_by_id.get(it.get("item_id")) or sessions_by_name.get(it.get("item"), [])
            seen_items.add(key)
    return JSONResponse({"assignments": result})


@router.get("/api/assignments/by-date")
def api_get_assignment_by_date(date: str):
    """A2 fix: 按精确 lesson_date 查 weekly_assignment (用于 conflict-check + edit-in-place 预填)

    返回: {"exists": bool, "data": {...} | null}
    - exists=false: 该日期无记录, 前端可 POST 创建
    - exists=true:  前端 POST 会撞车, 应弹 confirm 或调 PUT
    """
    import datetime as _dt
    try:
        lesson_date = _dt.date.fromisoformat(date)
    except (ValueError, TypeError):
        return JSONResponse({"ok": False, "error": "date 格式应为 YYYY-MM-DD"}, status_code=400)
    existing = db.get_weekly_assignment_by_date(lesson_date)
    if not existing:
        return JSONResponse({"ok": True, "exists": False, "data": None})
    return JSONResponse({
        "ok": True,
        "exists": True,
        "data": {
            "lesson_date": existing["lesson_date"].isoformat() if hasattr(existing["lesson_date"], "isoformat") else existing["lesson_date"],
            "items": existing.get("items") or [],
            "items_count": len(existing.get("items") or []),
            "notes": existing.get("notes") or "",
            "notes_preview": (existing.get("notes") or "")[:50],
            "images": existing.get("images") or [],
            "videos": existing.get("videos") or [],
            "stage_start": existing.get("stage_start").isoformat() if existing.get("stage_start") and hasattr(existing["stage_start"], "isoformat") else existing.get("stage_start"),
            "stage_end": existing.get("stage_end").isoformat() if existing.get("stage_end") and hasattr(existing["stage_end"], "isoformat") else existing.get("stage_end"),
            "stage_order": existing.get("stage_order"),
        }
    })


@router.get("/api/assignments/by-item")
def api_assignments_by_item(item_id: Optional[int] = None, item: Optional[str] = None, limit: int = 3):
    """查询某科目最近 N 次老师要求 (需求3, 2026-08-09).

    按 item_id 优先, 其次按科目名匹配 (兼容历史数据 item_id 为 null 的记录).
    返回 [{lesson_date, metronome, requirements}] 倒序 (最新在前), 默认 3 条.
    """
    import datetime as _dt
    if item_id is None and not item:
        return JSONResponse({"ok": False, "error": "需要 item_id 或 item 参数"}, status_code=400)
    assignments = db.get_weekly_assignments_in_range(
        _dt.date(2000, 1, 1), _dt.date.today() + _dt.timedelta(days=365)
    )
    item_rows = db.get_practice_items(active_only=False, include_archived=True)
    sessions_by_id = {
        it["item_id"]: practice_module.parse_practice_sessions(it.get("content_options"))
        for it in item_rows
    }
    sessions_by_name = {it["name"]: sessions_by_id.get(it["item_id"], []) for it in item_rows}
    matches = []
    for a in assignments:
        for it in a.get("items", []):
            if item_id is not None and it.get("item_id") == item_id:
                pass
            elif item and it.get("item") == item:
                pass
            else:
                continue
            ld = a["lesson_date"]
            ld_str = ld.isoformat() if hasattr(ld, "isoformat") else str(ld)[:10]
            matches.append({
                "lesson_date": ld_str,
                "metronome": it.get("metronome") or "",
                "requirements": it.get("requirements") or it.get("requirement") or "",
                "metronome_segments": it.get("metronome_segments") or [],  # 需求4: 多档速度
                "sessions": it.get("sessions") if isinstance(it.get("sessions"), list) else [],
            })
            break  # 同一条记录该科目只算一次
    matches.sort(key=lambda x: x["lesson_date"], reverse=True)
    # 只给最新一条回落科目预置环节；历史记录没存 sessions 就保持空。
    if matches and not matches[0]["sessions"]:
        matches[0]["sessions"] = sessions_by_id.get(item_id) or sessions_by_name.get(item, [])
    return JSONResponse({"history": matches[:max(1, limit)]})


@router.get("/api/assignments/latest-requirements")
def api_latest_requirements():
    """每科目最近一次非空的老师要求 (预填用, B1 语义 2026-08-09).

    - 用 db.get_weekly_assignments_in_range (双后端兼容), 不用裸 cursor
      (裸 cursor 在 MySQL 返 tuple, row["items"] 抛错被吞 -> 线上一直空)
    - 返回含 lesson_date 来源日期, 供前端标注 "上次 YYYY-MM-DD"
    - 最近一次要求为空时回退到更早的非空要求
    """
    import datetime as _dt
    result = {}
    assignments = db.get_weekly_assignments_in_range(
        _dt.date(2000, 1, 1), _dt.date.today() + _dt.timedelta(days=365)
    )
    # 按 lesson_date 倒序 (最新在前)
    assignments.sort(key=lambda a: a["lesson_date"], reverse=True)
    for a in assignments:
        ld = a["lesson_date"]
        ld_str = ld.isoformat() if hasattr(ld, "isoformat") else str(ld)[:10]
        for it in a.get("items", []):
            iid = it.get("item_id")
            if not iid:
                continue
            req = it.get("requirements") or it.get("requirement") or ""
            if iid in result:
                # 该科目已有更新的记录; 若更新的要求为空, 用这条旧的非空要求补
                if not result[iid]["requirements"] and req:
                    result[iid]["requirements"] = req
                    result[iid]["metronome"] = it.get("metronome") or ""
                    result[iid]["lesson_date"] = ld_str
                continue
            result[iid] = {
                "requirements": req,
                "metronome": it.get("metronome") or "",
                "lesson_date": ld_str,
            }
    return JSONResponse({"items": result})


def _format_assignment_item(it: dict) -> dict:
    """把前端录入的一条科目要求整理成落库结构。

    sessions 是结构化练习环节（名称 / BPM / 音符 / 环节要求）。同时保留平铺的
    metronome 与 requirements，老消费者（小程序、旧练习页）不用改也能读。
    """
    segments = it.get("metronome_segments") or []
    sessions = practice_module.parse_practice_sessions(it.get("sessions") or [])
    metro = it.get("metronome", "") or ""
    if segments:
        metro = " / ".join(s.get("tempo", "") for s in segments if s.get("tempo"))
    requirements = it.get("requirement", it.get("requirements", "")) or ""
    if sessions and not metro:
        metro = " / ".join(f"{s['note']}={s['bpm']}" for s in sessions if s.get("bpm"))
    if sessions and not requirements:
        requirements = "\n".join(
            f"{s['name']}：{s['requirement']}" if s.get("requirement") else s["name"]
            for s in sessions
        )
    return {
        "item": it.get("item", ""),
        "item_id": it.get("item_id"),
        "metronome": metro,
        "requirements": requirements,
        "metronome_segments": segments or None,
        "sessions": sessions or None,
    }


def _sync_library_visible_to_assignment(
    prev_by_item: Dict[int, Optional[str]],
    item_sessions: List,
    clear_item_ids: List[int],
    synced_ids: List[int],
) -> List[str]:
    """当前周期被老师要求改写后，备选库的可见集合跟上这次 content_options。

    隐藏项留在库里（is_visible=0），不删除。只在 is_current 时调用。
    同一科目既写入又清空时，清空覆盖写入（与周期层先写再清一致）。
    返回各条失败信息；全部成功返回 []。
    """
    from src.practice_session_library import sync_from_content_options

    written: Dict[int, List] = {}
    for iid, sessions in item_sessions:
        written[int(iid)] = practice_module.parse_practice_sessions(sessions)
    for iid in clear_item_ids:
        written[int(iid)] = []
    errors: List[str] = []
    for raw_id in synced_ids:
        iid = int(raw_id)
        if iid not in written:
            continue
        try:
            sync_from_content_options(
                iid,
                written[iid],
                source="assignment",
                previous_content_options=prev_by_item.get(iid),
            )
        except Exception as err:
            logger.warning("老师要求同步备选库失败 item_id=%s: %s", iid, err)
            errors.append(str(err))
    return errors


def _sync_assignment_sessions_to_practice(
    lesson_date,
    formatted_items: List[Dict],
    raw_items: Optional[List[Dict]] = None,
    prev_assignment: Optional[Dict] = None,
    stage_order_explicit: bool = False,
) -> Optional[Dict]:
    """把老师要求里设置的练习环节自动同步到对应练习周期与 config/practice 科目。

    对 mock db 测试保持防御：如果 db 未提供真实 dict 记录则静默跳过，避免破坏旧单测。
    """
    if not hasattr(db, "sync_assignment_cycle_sessions"):
        return None
    try:
        saved = db.get_weekly_assignment_by_date(lesson_date)
    except Exception:
        return None
    if not isinstance(saved, dict):
        return None
    saved_items = saved.get("items")
    if not isinstance(saved_items, list):
        return None

    stage_order = saved.get("stage_order")
    if stage_order is not None:
        try:
            stage_order = int(stage_order)
        except (TypeError, ValueError):
            stage_order = None
    stage_start = saved.get("stage_start")
    stage_end = saved.get("stage_end")
    stage_start_s = stage_start.isoformat() if hasattr(stage_start, "isoformat") else (str(stage_start)[:10] if stage_start else None)
    stage_end_s = stage_end.isoformat() if hasattr(stage_end, "isoformat") else (str(stage_end)[:10] if stage_end else None)

    item_sessions = []
    for it in saved_items:
        if not isinstance(it, dict):
            continue
        iid = it.get("item_id")
        sessions = it.get("sessions")
        if isinstance(iid, int) and isinstance(sessions, list) and sessions:
            item_sessions.append((iid, sessions))

    clear_item_ids: List[int] = []
    if isinstance(raw_items, list):
        prev_had_sessions = set()
        if isinstance(prev_assignment, dict):
            prev_had_sessions = {
                it.get("item_id")
                for it in (prev_assignment.get("items") or [])
                if isinstance(it, dict) and isinstance(it.get("item_id"), int) and isinstance(it.get("sessions"), list) and it.get("sessions")
            }
        # 省略 sessions 会把作业 JSON 里的环节丢掉，但当前周期副本还在。
        # 之后显式 sessions: [] 仍要清空这份副本，不能只看上一份作业 JSON。
        content_nonempty = set()
        lesson_s = lesson_date.isoformat() if hasattr(lesson_date, "isoformat") else str(lesson_date)[:10]
        editing_current_lesson = False
        try:
            current_cycle = db.get_current_practice_cycle() if hasattr(db, "get_current_practice_cycle") else None
        except Exception:
            current_cycle = None
        if isinstance(current_cycle, dict):
            raw_ld = current_cycle.get("lesson_date")
            if hasattr(raw_ld, "isoformat"):
                raw_ld = raw_ld.isoformat()
            current_ld = str(raw_ld)[:10] if raw_ld else ""
            editing_current_lesson = bool(current_ld) and current_ld == lesson_s
        if editing_current_lesson:
            try:
                for it in db.get_practice_items(active_only=False, include_archived=True):
                    iid = int(it["item_id"])
                    if practice_module.parse_practice_sessions(it.get("content_options")):
                        content_nonempty.add(iid)
            except Exception:
                content_nonempty = set()
        if prev_had_sessions or content_nonempty:
            for raw_it in raw_items:
                if not isinstance(raw_it, dict) or "sessions" not in raw_it:
                    continue
                iid = raw_it.get("item_id")
                try:
                    iid_int = int(iid) if iid is not None else None
                except (TypeError, ValueError):
                    iid_int = None
                if iid_int is None:
                    continue
                if iid_int not in prev_had_sessions and iid_int not in content_nonempty:
                    continue
                parsed = practice_module.parse_practice_sessions(raw_it.get("sessions") or [])
                if not parsed:
                    clear_item_ids.append(iid_int)

    sync_kwargs = dict(
        lesson_date=lesson_date.isoformat() if hasattr(lesson_date, "isoformat") else str(lesson_date)[:10],
        stage_order=stage_order,
        stage_start=stage_start_s,
        stage_end=stage_end_s,
        item_sessions=item_sessions,
        clear_item_ids=clear_item_ids,
    )
    # 备选库同步要用「写入前」的 content_options 做回填。周期层会覆盖当前副本。
    prev_by_item: Dict[int, Optional[str]] = {}
    touch_ids = {int(iid) for iid, _ in item_sessions} | {int(iid) for iid in clear_item_ids}
    if touch_ids:
        try:
            for it in db.get_practice_items(active_only=False, include_archived=True):
                iid = int(it["item_id"])
                if iid in touch_ids:
                    prev_by_item[iid] = it.get("content_options")
        except Exception:
            prev_by_item = {}
    try:
        try:
            res = db.sync_assignment_cycle_sessions(
                **sync_kwargs,
                stage_order_explicit=stage_order_explicit,
            )
        except TypeError:
            res = db.sync_assignment_cycle_sessions(**sync_kwargs)
        if isinstance(res, dict):
            library_errors: List[str] = []
            if res.get("is_current") and res.get("synced_item_ids"):
                library_errors = _sync_library_visible_to_assignment(
                    prev_by_item, item_sessions, clear_item_ids, res["synced_item_ids"]
                )
            out = {**res, "sync_ok": True, "sync_error": None, "library_sync_ok": not library_errors}
            if library_errors:
                out["library_sync_error"] = "; ".join(library_errors)
            return out
        return {
            "sync_ok": True,
            "sync_error": None,
            "cycle_id": None,
            "synced_item_ids": [],
            "library_sync_ok": True,
        }
    except Exception as e:
        logger.exception("sync_assignment_cycle_sessions failed for %s", lesson_date)
        return {
            "sync_ok": False,
            "sync_error": str(e),
            "cycle_id": None,
            "synced_item_ids": [],
        }


@router.post("/api/assignments")
async def api_create_assignment(request: Request):
    """录入老师要求 (A2 fix: lesson_date 冲突检测, 返回 409 让前端弹 confirm)"""
    body = json.loads(await request.body())
    lesson_date_str = body.get("lesson_date")
    items = body.get("items", [])  # [{item, item_id, requirement}]
    notes = body.get("notes", "")
    images = body.get("images", None)  # optional: list of image urls
    videos = body.get("videos", None)  # optional: list of video dicts
    force = body.get("force", False)  # A2: true 表示用户已 confirm 覆盖, 跳过 409

    if not lesson_date_str:
        # 自动推算最近已上课日期
        from src.models import LessonStatus
        lessons = db.get_all_lessons()
        attended = [l for l in lessons if l.status == LessonStatus.ATTENDED]
        if attended:
            lesson_date = max(attended, key=lambda l: l.date).date
        else:
            return JSONResponse({"ok": False, "error": "无已上课记录，请指定 lesson_date"}, status_code=400)
    else:
        import datetime as dt
        lesson_date = dt.date.fromisoformat(lesson_date_str)

    if not items:
        return JSONResponse({"ok": False, "error": "请提供练习项目和要求"}, status_code=400)

    # A2 fix: 冲突检测 — 同 lesson_date 已有 weekly_assignment 时返 409
    # 让前端弹 confirm modal, 用户确认后调 PUT 或改日期
    # try/except 兼容 mock 测试 (MagicMock 不该触发真 DB 查询, 序列化失败, etc.)
    # P0 fix: 真 DB 返回 dict, 用 existing.get('items') 而不是 getattr(existing, 'items')
    # getattr(dict, 'items') 会取到内置方法 dict.items (bound method), isinstance(method, list) 永远 False
    if not force:
        existing = None
        try:
            existing = db.get_weekly_assignment_by_date(lesson_date)
        except Exception:
            existing = None
        # 真 DB 返回 None 或 dict (有 'items' 字段, list 类型);
        # MagicMock 模拟时 existing 也是 MagicMock (没 get 方法或 get 返 MagicMock)
        # 只在 existing 真存在 + 是 dict + items 是 list (表明真 DB 命中) 时才返 409
        existing_items = None
        if isinstance(existing, dict):
            try:
                existing_items = existing.get("items")
            except Exception:
                existing_items = None
        if existing is not None and isinstance(existing_items, list):
            try:
                items_count = len(existing.get("items") or [])
            except TypeError:
                items_count = 0
            try:
                existing_ld = existing.get("lesson_date")
                ld_iso = existing_ld.isoformat() if hasattr(existing_ld, 'isoformat') else str(existing_ld)
            except Exception:
                ld_iso = str(lesson_date)
            try:
                notes_preview = (existing.get("notes") or "")[:50]
            except Exception:
                notes_preview = ""
            try:
                stage_start_raw = existing.get("stage_start")
                stage_start_iso = stage_start_raw.isoformat() if hasattr(stage_start_raw, 'isoformat') else stage_start_raw
            except Exception:
                stage_start_iso = None
            try:
                stage_end_raw = existing.get("stage_end")
                stage_end_iso = stage_end_raw.isoformat() if hasattr(stage_end_raw, 'isoformat') else stage_end_raw
            except Exception:
                stage_end_iso = None
            try:
                stage_order = existing.get("stage_order")
            except Exception:
                stage_order = None
            return JSONResponse({
                "ok": False,
                "error": "conflict",
                "conflict": True,
                "message": f"上课日期 {lesson_date.isoformat()} 已有老师要求",
                "existing": {
                    "lesson_date": ld_iso,
                    "items_count": items_count,
                    "notes_preview": notes_preview,
                    "stage_start": stage_start_iso,
                    "stage_end": stage_end_iso,
                    "stage_order": stage_order,
                },
            }, status_code=409)

    # 格式化 items（含 metronome_segments 多档速度 + sessions 结构化环节）
    formatted = [_format_assignment_item(it) for it in items]

    save_kwargs = {"notes": notes or None, "images": images}
    if videos is not None:
        save_kwargs["videos"] = videos
    try:
        db.save_weekly_assignment(lesson_date, formatted, **save_kwargs)
    except TypeError:
        db.save_weekly_assignment(lesson_date, formatted, notes=notes or None, images=images)

    # Stage 字段覆盖：UI 显示值优先于自动推算
    import datetime as dt
    stage_overrides = {}
    stage_start_raw = body.get("stage_start")
    stage_end_raw = body.get("stage_end")
    stage_order_raw = body.get("stage_order")
    if stage_start_raw:
        stage_overrides["stage_start"] = dt.date.fromisoformat(stage_start_raw).isoformat()
    if stage_end_raw:
        stage_overrides["stage_end"] = dt.date.fromisoformat(stage_end_raw).isoformat()
    if stage_order_raw is not None:
        stage_overrides["stage_order"] = int(stage_order_raw)
    if stage_overrides:
        set_clause = ", ".join(f"{k} = ?" for k in stage_overrides)
        vals = list(stage_overrides.values()) + [lesson_date.isoformat()]
        with db._get_connection() as conn:
            db_adapter.execute(conn, f"UPDATE weekly_assignments SET {set_clause} WHERE lesson_date = ?", vals)
            conn.commit()

    stage_order_explicit = body.get("stage_order") not in (None, "")
    sync_res = _sync_assignment_sessions_to_practice(
        lesson_date,
        formatted,
        raw_items=items,
        stage_order_explicit=stage_order_explicit,
    )
    resp_payload = {"ok": True, "lesson_date": lesson_date.isoformat()}
    if isinstance(sync_res, dict):
        sync_ok = bool(sync_res.get("sync_ok", True))
        resp_payload["sync_ok"] = sync_ok
        if not sync_ok:
            resp_payload["sync_error"] = sync_res.get("sync_error") or "同步练习环节失败"
        else:
            resp_payload["cycle_id"] = sync_res.get("cycle_id")
            resp_payload["synced_items"] = sync_res.get("synced_item_ids") or []
            resp_payload["is_current"] = bool(sync_res.get("is_current", True))
            resp_payload["library_sync_ok"] = bool(sync_res.get("library_sync_ok", True))
            if resp_payload["library_sync_ok"] is False:
                resp_payload["library_sync_error"] = sync_res.get("library_sync_error") or ""
    return JSONResponse(resp_payload)


@router.put("/api/assignments/{lesson_date}")
async def api_update_assignment(lesson_date: str, request: Request):
    """更新指定上课日期的老师要求（全量替换 items/images/notes/videos）"""
    body = json.loads(await request.body())
    items = body.get("items", [])
    notes = body.get("notes", "")
    images = body.get("images", None)
    videos = body.get("videos", None)

    import datetime as dt
    ld = dt.date.fromisoformat(lesson_date)

    prev_assignment = None
    try:
        prev_assignment = db.get_weekly_assignment_by_date(ld)
    except Exception:
        prev_assignment = None

    # 保留未显式传入的 images / videos (P0 防静默清空)
    if images is None or videos is None:
        existing = prev_assignment if isinstance(prev_assignment, dict) else db.get_weekly_assignment(ld)
        if existing:
            if images is None and existing.get("images"):
                images = existing["images"]
            if videos is None and existing.get("videos"):
                videos = existing["videos"]

    formatted = [_format_assignment_item(it) for it in items]

    # 全量覆盖：先删旧数据再 insert
    with db._get_connection() as conn:
        db_adapter.execute(conn, "DELETE FROM weekly_assignments WHERE lesson_date = ?", (ld.isoformat(),))
        conn.commit()
    put_kwargs = {"notes": notes or None, "images": images}
    if videos is not None:
        put_kwargs["videos"] = videos
    try:
        db.save_weekly_assignment(ld, formatted, **put_kwargs)
    except TypeError:
        db.save_weekly_assignment(ld, formatted, notes=notes or None, images=images)

    # Stage 字段覆盖（同 POST 逻辑）
    stage_overrides = {}
    stage_start_raw = body.get("stage_start")
    stage_end_raw = body.get("stage_end")
    stage_order_raw = body.get("stage_order")
    if stage_start_raw:
        stage_overrides["stage_start"] = dt.date.fromisoformat(stage_start_raw).isoformat()
    if stage_end_raw:
        stage_overrides["stage_end"] = dt.date.fromisoformat(stage_end_raw).isoformat()
    if stage_order_raw is not None:
        stage_overrides["stage_order"] = int(stage_order_raw)
    if stage_overrides:
        set_clause = ", ".join(f"{k} = ?" for k in stage_overrides)
        vals = list(stage_overrides.values()) + [ld.isoformat()]
        with db._get_connection() as conn:
            db_adapter.execute(conn, f"UPDATE weekly_assignments SET {set_clause} WHERE lesson_date = ?", vals)
            conn.commit()

    stage_order_explicit = body.get("stage_order") not in (None, "")
    sync_res = _sync_assignment_sessions_to_practice(
        ld,
        formatted,
        raw_items=items,
        prev_assignment=prev_assignment,
        stage_order_explicit=stage_order_explicit,
    )
    resp_payload = {"ok": True, "lesson_date": lesson_date}
    if isinstance(sync_res, dict):
        sync_ok = bool(sync_res.get("sync_ok", True))
        resp_payload["sync_ok"] = sync_ok
        if not sync_ok:
            resp_payload["sync_error"] = sync_res.get("sync_error") or "同步练习环节失败"
        else:
            resp_payload["cycle_id"] = sync_res.get("cycle_id")
            resp_payload["synced_items"] = sync_res.get("synced_item_ids") or []
            resp_payload["is_current"] = bool(sync_res.get("is_current", True))
            resp_payload["library_sync_ok"] = bool(sync_res.get("library_sync_ok", True))
            if resp_payload["library_sync_ok"] is False:
                resp_payload["library_sync_error"] = sync_res.get("library_sync_error") or ""
    return JSONResponse(resp_payload)


@router.delete("/api/assignments/{lesson_date}")
def api_delete_assignment(lesson_date: str):
    """删除指定上课日期的老师要求"""
    import datetime as dt
    ld = dt.date.fromisoformat(lesson_date)
    with db._get_connection() as conn:
        db_adapter.execute(conn, "DELETE FROM weekly_assignments WHERE lesson_date = ?", (ld.isoformat(),))
        conn.commit()
    rolled_back = []
    try:
        if hasattr(db, "cleanup_assignment_cycle_on_delete"):
            rolled_back = db.cleanup_assignment_cycle_on_delete(ld.isoformat()) or []
    except Exception:
        logger.exception("cleanup_assignment_cycle_on_delete failed for %s", lesson_date)
        rolled_back = []
    if isinstance(rolled_back, list) and rolled_back:
        from src.practice_session_library import sync_from_content_options
        for pair in rolled_back:
            try:
                item_id, sessions = pair
                sync_from_content_options(int(item_id), sessions, source="config")
            except Exception as err:
                logger.warning("删除作业回滚后同步备选库失败 item_id=%s: %s", pair[0] if pair else "?", err)
    return JSONResponse({"ok": True})


# ── 配图与视频上传 ────────────────────────────────────────────────────────────
import uuid as _uuid

_UPLOAD_RAW = Path(__file__).resolve().parent.parent.parent.parent / "data" / "uploads" / "raw"
_UPLOAD_RAW.mkdir(parents=True, exist_ok=True)

_UPLOAD_VIDEOS = Path(__file__).resolve().parent.parent.parent.parent / "data" / "uploads" / "videos"
_UPLOAD_VIDEOS.mkdir(parents=True, exist_ok=True)

# 2026-08-09 (需求6): 只接受 jpg/png. HEIC/HEIF 直接拒绝 (CloudRun Linux 容器无 sips,
# 历史 heic 配图在 Chrome 无法预览; dad 拍板: 用户自行转格式, 上传端拦截).
_ALLOWED_EXTS = (".jpg", ".jpeg", ".png")

_ALLOWED_VIDEO_EXTS = (".mp4", ".mov")
MAX_VIDEO_SIZE = 200 * 1024 * 1024  # 200MB


@router.post("/api/assignments/upload")
async def api_upload_assignment_image(file: UploadFile = File(...)):
    """上传配图 (PR-F: 有 COS 配置存 COS, 否则回落本地 data/uploads/raw/)."""
    ext = Path(file.filename).suffix.lower() if file.filename else ""
    if ext not in _ALLOWED_EXTS:
        hint = "支持 jpg / jpeg / png 格式"
        if ext in (".heic", ".heif"):
            hint = "不支持 HEIC/HEIF 格式, 请先转为 jpg 或 png 后再上传"
        return JSONResponse({"ok": False, "error": f"不支持的格式: {ext}. {hint}"}, status_code=400)

    fname = f"{_uuid.uuid4().hex}{ext}"
    content = await file.read()

    # PR-F: COS 可用 → 存云; 否则本地回落 (开发环境)
    from ..cos_client import cos_uploader
    if cos_uploader.is_available:
        try:
            ctype = "image/png" if ext == ".png" else "image/jpeg"
            url = cos_uploader.upload(fname, content, ctype)
        except Exception as e:
            return JSONResponse({"ok": False, "error": f"COS 上传失败: {e}"}, status_code=500)
        return JSONResponse({"ok": True, "url": url, "filename": fname})

    # ---- 本地回落 (无 COS 配置, 开发环境) ----
    dest = _UPLOAD_RAW / fname
    dest.write_bytes(content)

    return JSONResponse({
        "ok": True,
        "url": f"/uploads/raw/{fname}",
        "filename": fname,
    })


@router.post("/api/assignments/upload-video")
async def api_upload_assignment_video(file: UploadFile = File(...)):
    """上传老师示范视频 (Sprint 26083001).

    - 后端硬限制 200MB, 流式分块写入临时文件并校验大小, 防 OOM
    - 白名单仅支持 .mp4, .mov (拒 .webm / .avi 等 iOS 兼容差格式)
    - COS 可用传 COS (videos/ 前缀), 否则本地回落 data/uploads/videos/
    """
    import tempfile
    import shutil

    ext = Path(file.filename).suffix.lower() if file.filename else ""
    if ext not in _ALLOWED_VIDEO_EXTS:
        return JSONResponse(
            {"ok": False, "error": f"不支持的格式: {ext}。仅支持 .mp4 和 .mov 格式视频"},
            status_code=400,
        )

    fname = f"{_uuid.uuid4().hex}{ext}"
    cos_key = f"videos/{fname}"
    ctype = "video/quicktime" if ext == ".mov" else "video/mp4"

    total_size = 0
    with tempfile.NamedTemporaryFile(delete=False) as tmp:
        tmp_path = Path(tmp.name)
        try:
            while chunk := await file.read(1024 * 1024):  # 1MB chunk
                total_size += len(chunk)
                if total_size > MAX_VIDEO_SIZE:
                    return JSONResponse(
                        {"ok": False, "error": "视频大小超过限制 (最大 200MB)"},
                        status_code=413,
                    )
                tmp.write(chunk)
            tmp.flush()
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise

    try:
        if total_size == 0:
            return JSONResponse(
                {"ok": False, "error": "上传的文件为空 (0 字节)"},
                status_code=400,
            )

        from ..cos_client import cos_uploader
        if cos_uploader.is_available:
            try:
                with open(tmp_path, "rb") as f_obj:
                    url = cos_uploader.upload_stream(cos_key, f_obj, ctype)
            except Exception as e:
                return JSONResponse({"ok": False, "error": f"COS 上传失败: {e}"}, status_code=500)
            return JSONResponse({
                "ok": True,
                "url": url,
                "filename": fname,
                "size": total_size,
                "mime": ctype,
            })

        # ---- 本地回落 (无 COS 配置, 开发环境) ----
        dest = _UPLOAD_VIDEOS / fname
        shutil.move(str(tmp_path), str(dest))

        return JSONResponse({
            "ok": True,
            "url": f"/uploads/videos/{fname}",
            "filename": fname,
            "size": total_size,
            "mime": ctype,
        })
    finally:
        tmp_path.unlink(missing_ok=True)


@router.get("/api/practice-month-summary")
def api_practice_month_summary(year: Optional[int] = None, month: Optional[int] = None):
    """月度练习汇总（用于月报生成）"""
    import datetime as dt
    today = dt.date.today()
    year = year or today.year
    month = month or today.month
    data = practice_module.get_month_summary(year, month)
    return JSONResponse({
        "year": year,
        "month": month,
        "total_minutes": data["total_minutes"],
        "total_seconds": data.get("total_seconds", pick_seconds(None, data["total_minutes"])),
        "practice_days": data["practice_days"],
        "item_totals": data["item_totals"],
        "item_seconds": data.get("item_seconds", {}),
        "daily_minutes": data.get("daily_minutes", {}),
        "daily_seconds": data.get("daily_seconds", {}),
    })


def _serialize_assignment(assignment):
    """序列化 weekly_assignment 对象"""
    if not assignment:
        return None
    result = {
        "items": assignment.get("items", []),
        "notes": assignment.get("notes", ""),
        "images": assignment.get("images", []),
        "videos": assignment.get("videos", []),
        "stage_order": assignment.get("stage_order"),
    }
    if "lesson_date" in assignment:
        ld = assignment["lesson_date"]
        result["lesson_date"] = ld.isoformat() if hasattr(ld, "isoformat") else str(ld)
    for k in ("stage_start", "stage_end"):
        v = assignment.get(k)
        if v:
            result[k] = v.isoformat() if hasattr(v, "isoformat") else str(v)
    return result


# ── 练习月报生成 API ─────────────────────────────────────────────────────────

@router.get("/api/practice-report/history")
def api_practice_report_history(year: Optional[int] = None, month: Optional[int] = None):
    """查询已生成的月报图片"""
    import datetime as dt
    with db._get_connection() as conn:
        cursor = conn.cursor()
        if year and month:
            cursor.execute(
                "SELECT * FROM practice_reports WHERE year=? AND month=? ORDER BY created_at DESC",
                (year, month)
            )
        else:
            cursor.execute("SELECT * FROM practice_reports ORDER BY year DESC, month DESC, created_at DESC")
        rows = cursor.fetchall()

    reports = []
    for row in rows:
        reports.append({
            "id": row["id"],
            "year": row["year"],
            "month": row["month"],
            "style": row["style"],
            "prompt": row["prompt"] or "",
            "image_url": f"/config/api/practice-report/image/{row['id']}",
            "created_at": row["created_at"],
        })
    return JSONResponse({"reports": reports})


@router.get("/api/practice-report/image/{report_id}")
def api_practice_report_image(report_id: int):
    """返回月报图片文件"""
    from fastapi.responses import FileResponse
    with db._get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT image_path FROM practice_reports WHERE id=?", (report_id,))
        row = cursor.fetchone()
    if not row:
        return JSONResponse({"error": "not found"}, status_code=404)
    import os
    if not os.path.exists(row["image_path"]):
        return JSONResponse({"error": "file missing"}, status_code=404)
    return FileResponse(row["image_path"], media_type="image/png")


@router.post("/api/practice-report/generate")
async def api_practice_report_generate(request: Request):
    """生成月报图片（SSE 流式状态输出）"""
    import datetime as dt
    import os
    import urllib.request
    from pathlib import Path
    from fastapi.responses import StreamingResponse

    body = json.loads(await request.body())
    year = body.get("year")
    month = body.get("month")
    style = body.get("style", "academic")

    if not year or not month:
        today = dt.date.today()
        year = year or today.year
        month = month or today.month

    # 项目根目录
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

    async def generate_stream():
        import asyncio
        import threading
        import queue

        result_queue = queue.Queue()

        def run_generation():
            try:
                # 步骤 1: 构建 prompt
                result_queue.put(("status", "构建 prompt..."))
                from src.report_templates import build_monthly_report_prompt
                prompt, aspect_ratio, data = build_monthly_report_prompt(year, month, style)
                result_queue.put(("status", f"Prompt 已构建（{len(prompt)} 字符）"))

                # 步骤 2: 调用 image_generate
                # 写入临时文件，通过 stdin 传给 hermes chat（避免命令行超长）
                import subprocess, tempfile
                result_queue.put(("status", "正在调用 hermes + FAL gpt-image-2 生成图片，约需 30-60 秒..."))
                query = f"用 image_generate 工具生成图片，prompt 如下，aspect_ratio 用 portrait：\n\n{prompt}"
                with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
                    f.write(query)
                    tmp_path = f.name
                # 用 shell 管道读取临时文件
                shell_cmd = f'hermes chat -q "$(cat {tmp_path})" -t image_gen --yolo -Q'
                proc = subprocess.Popen(
                    shell_cmd, shell=True,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    cwd=project_root, bufsize=1, text=True,
                )

                # 实时读取 stdout 每行输出
                output_lines = []
                for line in proc.stdout:
                    line = line.rstrip()
                    output_lines.append(line)
                    result_queue.put(("output", line))

                proc.wait(timeout=120)
                output = "\n".join(output_lines)
                result_queue.put(("status", f"hermes 进程结束 (exit={proc.returncode})"))

                # 清理临时文件
                import os
                os.unlink(tmp_path)

                # 从输出中提取图片路径或 URL
                image_source = None
                for line in output.split("\n"):
                    line = line.strip()
                    if "MEDIA:" in line:
                        parts = line.split("MEDIA:")
                        if len(parts) > 1:
                            candidate = parts[1].strip().split()[0]
                            if os.path.exists(candidate):
                                image_source = candidate
                                break
                    if line.startswith("http") and (".png" in line or ".jpg" in line or "fal" in line):
                        image_source = line
                        break
                    if line.startswith("/") and (line.endswith(".png") or line.endswith(".jpg")):
                        if os.path.exists(line):
                            image_source = line
                            break

                if not image_source:
                    result_queue.put(("error", f"未找到图片。hermes 输出:\n{output[:300]}"))
                    return

                result_queue.put(("status", "图片已获取，正在保存..."))

                # 步骤 3: 保存到本地
                report_dir = os.path.join(project_root, "data", "reports")
                os.makedirs(report_dir, exist_ok=True)
                filename = f"{year}-{month:02d}-练习报告-{style}.png"
                dest_path = os.path.join(report_dir, filename)

                if image_source.startswith("http"):
                    urllib.request.urlretrieve(image_source, dest_path)
                elif os.path.exists(image_source):
                    import shutil
                    shutil.copy2(image_source, dest_path)
                else:
                    result_queue.put(("error", f"图片路径无效: {image_source}"))
                    return

                result_queue.put(("status", "图片已保存，正在记录到数据库..."))

                # 步骤 4: 记录到数据库
                with db._get_connection() as conn:
                    cursor = conn.cursor()
                    cursor.execute(
                        "INSERT INTO practice_reports (year, month, style, prompt, image_path) VALUES (?, ?, ?, ?, ?)",
                        (year, month, style, prompt, dest_path)
                    )
                    report_id = cursor.lastrowid

                result_queue.put(("done", {
                    "ok": True,
                    "report_id": report_id,
                    "image_url": f"/config/api/practice-report/image/{report_id}",
                    "year": year,
                    "month": month,
                    "style": style,
                }))

            except Exception as e:
                result_queue.put(("error", str(e)))

        # 在后台线程运行
        thread = threading.Thread(target=run_generation)
        thread.start()

        # 流式输出状态
        while True:
            try:
                msg_type, msg_data = result_queue.get(timeout=120)
                if msg_type == "status":
                    yield f"data: {json.dumps({'type': 'status', 'message': msg_data})}\n\n"
                elif msg_type == "output":
                    yield f"data: {json.dumps({'type': 'output', 'message': msg_data})}\n\n"
                elif msg_type == "error":
                    yield f"data: {json.dumps({'type': 'error', 'message': msg_data})}\n\n"
                    break
                elif msg_type == "done":
                    yield f"data: {json.dumps({'type': 'done', 'data': msg_data})}\n\n"
                    break
            except queue.Empty:
                yield f"data: {json.dumps({'type': 'error', 'message': '生成超时（120秒）'})}\n\n"
                break

        thread.join(timeout=5)

    return StreamingResponse(
        generate_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }
    )


# ═══════════════════════════════════════════════════════════════════════════
# 设计系统服务监控 (uiux-asset-library intro demo 端口 9876)
#
# 跟 dizical 8765 主服务同风格: shell 脚本封装 + PIDFILE + lsof 兜底
# 不引 psutil, 简化显示 PID + uptime + port
# ═══════════════════════════════════════════════════════════════════════════

@router.get("/design", response_class=HTMLResponse)
def config_design(request: Request):
    """设计系统服务监控页 — 启动/重启/停止/打开 intro demo

    PIN 行为:
    - 默认要 PIN (跟 config-badge 一致, admin 操作)
    - `?demo=true` query param bypass PIN (展示给朋友看用)
    """
    from src.kid_app.app import render
    demo_mode = request.query_params.get("demo") == "true"
    return render(
        "config-design",
        active_nav="portal",  # sidebar: Portal
        pin_locked="false" if demo_mode else ("true" if db.get_setting("dad_pin") else "false"),
        demo_mode=demo_mode,
    )


_SCRIPTS_DIR = Path(__file__).parent.parent.parent.parent / "scripts"


def _run_intro_script(name: str) -> dict:
    """调 scripts/intro-{name}.sh, 返 {'ok': bool, 'stdout': str, 'stderr': str, 'returncode': int}"""
    script = _SCRIPTS_DIR / f"intro-{name}.sh"
    if not script.exists():
        return {"ok": False, "stdout": "", "stderr": f"script not found: {script}", "returncode": -1}
    try:
        result = subprocess.run(
            ["bash", str(script)],
            capture_output=True,
            text=True,
            timeout=10,
        )
        return {
            "ok": result.returncode == 0,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "returncode": result.returncode,
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "stdout": "", "stderr": "script timeout (>10s)", "returncode": -2}
    except Exception as e:
        return {"ok": False, "stdout": "", "stderr": str(e), "returncode": -3}


@router.get("/api/design/status")
async def api_design_status():
    """获取 uiux-asset-library intro demo 服务状态 (PID / 端口 / uptime)

    返回 JSON (跟 scripts/intro-status.sh 一致, 多加 url 字段):
    {
      "running": bool,
      "pid": int|null,
      "port": 9876,
      "started_at": str|null (epoch),
      "uptime_seconds": int|null,
      "url": str|null,
      "stale": bool (PIDFILE stale 但端口被占)
    }
    """
    result = _run_intro_script("status")
    if not result["ok"]:
        return JSONResponse(
            {"error": "status script failed", "stderr": result["stderr"]},
            status_code=500,
        )
    # status.sh 输出 JSON, 直接 parse + 加 url 字段
    try:
        data = json.loads(result["stdout"])
    except json.JSONDecodeError:
        return JSONResponse(
            {"error": "status script returned non-JSON", "stdout": result["stdout"]},
            status_code=500,
        )
    if data.get("running"):
        data["url"] = f"http://localhost:{data['port']}/demos/dizicute-intro/intro.html"
    else:
        data["url"] = None
    return JSONResponse(data)


@router.post("/api/design/start")
async def api_design_start():
    """启动 intro demo 服务

    返回 JSON: {ok: bool, message: str, pid: int|null}
    """
    # 先查状态, 如果已在跑就返 ok + 当前 PID (避免重复启动)
    status_result = _run_intro_script("status")
    try:
        status_data = json.loads(status_result["stdout"]) if status_result["ok"] else {}
    except json.JSONDecodeError:
        status_data = {}
    if status_data.get("running"):
        return JSONResponse({
            "ok": True,
            "message": "already running",
            "pid": status_data.get("pid"),
        })

    result = _run_intro_script("start")
    return JSONResponse({
        "ok": result["ok"],
        "message": result["stdout"] if result["ok"] else result["stderr"],
        "pid": None,  # start 后需要再查 status 才知 PID
    })


@router.post("/api/design/restart")
async def api_design_restart():
    """重启 intro demo 服务 (stop + start)

    返回 JSON: {ok: bool, message: str}
    """
    result = _run_intro_script("restart")
    return JSONResponse({
        "ok": result["ok"],
        "message": result["stdout"] if result["ok"] else result["stderr"],
    })


@router.post("/api/design/stop")
async def api_design_stop():
    """停止 intro demo 服务

    返回 JSON: {ok: bool, message: str}
    """
    result = _run_intro_script("stop")
    return JSONResponse({
        "ok": result["ok"],
        "message": result["stdout"] if result["ok"] else result["stderr"],
    })


# ─── 练习页配置 ─────────────────────────────────────────────────────────────
# 视觉参数进 settings 表（key-value），不新增表或列。
# 本轮：计时开始时票卡蒙版颜色。以后的 practice 页参数沿同一组接口加字段。

PRACTICE_MASK_COLOR_KEY = "practice_mask_color"
PRACTICE_MASK_OPACITY_KEY = "practice_mask_opacity"
DEFAULT_PRACTICE_MASK_COLOR = "rgba(44, 62, 80, 0.35)"
DEFAULT_PRACTICE_MASK_OPACITY = "0.35"

_MASK_HEX_RE = re.compile(r"#([0-9a-fA-F]{3}|[0-9a-fA-F]{4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})")
_MASK_RGB_RE = re.compile(
    r"rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*(?:,\s*([0-9]*\.?[0-9]+)\s*)?\)",
    re.IGNORECASE,
)


def _format_mask_opacity(value: float) -> str:
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return text if text else "0"


def _parse_mask_rgb(raw) -> Optional[tuple]:
    """合法 #hex / rgb() / rgba() → (r, g, b)。alpha 只检查范围，不作为结果。"""
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    hex_match = _MASK_HEX_RE.fullmatch(text)
    if hex_match:
        digits = hex_match.group(1)
        if len(digits) in (3, 4):
            digits = "".join(ch * 2 for ch in digits)
        return tuple(int(digits[i:i + 2], 16) for i in (0, 2, 4))
    rgb_match = _MASK_RGB_RE.fullmatch(text)
    if not rgb_match:
        return None
    channels = tuple(int(rgb_match.group(i)) for i in (1, 2, 3))
    if any(channel > 255 for channel in channels):
        return None
    if rgb_match.group(4) is not None:
        alpha = float(rgb_match.group(4))
        if alpha < 0 or alpha > 1:
            return None
    return channels


def _parse_mask_opacity(raw) -> Optional[float]:
    if isinstance(raw, bool) or raw is None:
        return None
    if isinstance(raw, (int, float)):
        value = float(raw)
    elif isinstance(raw, str):
        text = raw.strip()
        if not text:
            return None
        try:
            value = float(text)
        except ValueError:
            return None
    else:
        return None
    if value < 0 or value > 1:
        return None
    return round(value, 4)


def _read_practice_page_settings() -> Dict[str, str]:
    from src.kid_app.app import get_setting
    color = get_setting(PRACTICE_MASK_COLOR_KEY, DEFAULT_PRACTICE_MASK_COLOR)
    opacity = get_setting(PRACTICE_MASK_OPACITY_KEY, DEFAULT_PRACTICE_MASK_OPACITY)
    return {"mask_color": color, "mask_opacity": opacity}


@router.get("/practice-page", response_class=HTMLResponse)
def config_practice_page():
    """练习页配置：practice 页视觉参数。"""
    from src.kid_app.app import render, get_setting
    current = _read_practice_page_settings()
    return render(
        "config-practice-page",
        active_nav="portal",
        pin_locked="true" if get_setting("dad_pin") else "false",
        mask_color=current["mask_color"],
        mask_opacity=current["mask_opacity"],
    )


@router.get("/api/practice-page/settings")
def api_get_practice_page_settings():
    """读练习页视觉参数。未设置时返回默认蒙版，不写库。"""
    current = _read_practice_page_settings()
    return JSONResponse({"ok": True, **current})


@router.post("/api/practice-page/settings")
async def api_set_practice_page_settings(request: Request):
    """写计时蒙版颜色。只落 practice_mask_color 与 practice_mask_opacity。"""
    from src.kid_app.app import get_setting, set_setting
    try:
        body = json.loads(await request.body() or b"")
    except json.JSONDecodeError:
        return JSONResponse({"ok": False, "error": "请求不是合法的 JSON"}, status_code=400)
    if not isinstance(body, dict):
        return JSONResponse({"ok": False, "error": "请求不是合法的 JSON"}, status_code=400)

    if "mask_color" not in body or "mask_opacity" not in body:
        return JSONResponse(
            {"ok": False, "error": "请提供蒙版颜色和透明度"},
            status_code=400,
        )

    rgb = _parse_mask_rgb(body.get("mask_color"))
    if rgb is None:
        return JSONResponse(
            {"ok": False, "error": "颜色格式不对，请用 #十六进制、rgb() 或 rgba()"},
            status_code=400,
        )
    opacity = _parse_mask_opacity(body.get("mask_opacity"))
    if opacity is None:
        return JSONResponse(
            {"ok": False, "error": "透明度要在 0 到 1 之间"},
            status_code=400,
        )

    stored_pin = get_setting("dad_pin")
    pin = body.get("pin", "")
    if stored_pin and pin != stored_pin:
        return JSONResponse({"ok": False, "error": "PIN 不对"}, status_code=401)

    opacity_text = _format_mask_opacity(opacity)
    color_text = f"rgba({rgb[0]}, {rgb[1]}, {rgb[2]}, {opacity_text})"
    set_setting(PRACTICE_MASK_COLOR_KEY, color_text)
    set_setting(PRACTICE_MASK_OPACITY_KEY, opacity_text)
    return JSONResponse({
        "ok": True,
        "mask_color": color_text,
        "mask_opacity": opacity_text,
    })
