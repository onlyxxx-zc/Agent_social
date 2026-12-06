"""给原样拷来的观澜页面提供它原来的 /api 路径。数据仍来自本项目的账号会话。"""
import asyncio
import base64
import shutil
import threading

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.core.logger import app_logger
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.platforms.browser import login_and_wait
from app.platforms.jobs import collect_user, load_overview, overview_path
from app.platforms.runtime import account_dir, read_status, write_json
from app.services.content_covers import (
    list_available_product_covers,
    resolve_covers_for_rows,
    set_content_cover,
)
from app.services.ops_sync import STALE_SECONDS, is_stale
from app.services.platform_metrics import normalize_title, save_metric_rows

router = APIRouter(tags=["Guanlan"])

_PID = {"xhs": "xiaohongshu", "douyin": "douyin", "wechat": "wechat"}
_REFRESHING: dict[str, bool] = {}
_REFRESH_LOCK = threading.Lock()


def _style(pid: str) -> str:
    return _PID.get(pid, "")


def _qr_data(user_id: str, style: str) -> str:
    path = account_dir(user_id, style) / "qr.png"
    if not path.is_file():
        return ""
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def _state(user_id: str, pid: str) -> dict:
    style = _style(pid)
    if not style:
        return {
            "state": "disconnected",
            "qr": None,
            "expiresIn": 0,
            "nickname": "",
            "lastRefresh": "",
            "message": "这个平台还没有接进助手",
            "error": None,
        }
    current = read_status(user_id, style)
    state = current["state"]
    qr = None
    expires = 0
    if state == "waiting_scan":
        qr = _qr_data(user_id, style)
        state = "qr_ready" if qr else "qr_loading"
        expires = 180
    elif state == "connected":
        state = "connected"
    return {
        "state": state,
        "qr": qr,
        "expiresIn": expires,
        "nickname": "",
        "lastRefresh": current.get("updated_at") or "",
        "message": current.get("message") or "",
        "error": current.get("message") if state == "error" else None,
    }


def _rows(user_id: str, style: str) -> list[dict]:
    payload = load_overview(user_id)
    return [item for item in payload["contents"] if item.get("platform") == style]


def _account_fans(user_id: str, style: str) -> int:
    account = (load_overview(user_id)["accounts"].get(style) or {})
    return int(account.get("fans") or 0)


def _collected_at(user_id: str) -> str | None:
    return load_overview(user_id)["collected_at"] or None


def _syncing(user_id: str) -> bool:
    with _REFRESH_LOCK:
        return bool(_REFRESHING.get(user_id))


def _maybe_sync(user_id: str) -> bool:
    """运营台是打开就同步：数据超过一分钟就在后台采一次，页面再自己拉结果。"""
    if _syncing(user_id):
        return True
    if not is_stale(_collected_at(user_id) or "", STALE_SECONDS):
        return False
    with _REFRESH_LOCK:
        if _REFRESHING.get(user_id):
            return True
        _REFRESHING[user_id] = True
    threading.Thread(target=_refresh_job, args=(user_id,), daemon=True).start()
    return True


def _cover_fields(cover: dict | None) -> dict:
    if not cover:
        return {
            "cover": None,
            "coverAssetId": "",
            "coverProductName": "",
            "coverSource": "",
        }
    return {
        "cover": cover.get("url") or None,
        "coverAssetId": cover.get("asset_id") or "",
        "coverProductName": cover.get("product_name") or "",
        "coverSource": cover.get("source") or "",
    }


def _xhs_note(item: dict, cover: dict | None = None) -> dict:
    return {
        "title": item.get("title") or "",
        "postDate": item.get("snapshot_date") or "",
        "read": int(item.get("views") or 0),
        "likes": int(item.get("likes") or 0),
        "collects": int(item.get("favorites") or 0),
        "comments": int(item.get("comments") or 0),
        "shares": int(item.get("shares") or 0),
        "fansGain": int(item.get("follows") or 0),
        "ctr": "",
        **_cover_fields(cover),
    }


def _video(item: dict, cover: dict | None = None) -> dict:
    return {
        "title": item.get("title") or "",
        "date": item.get("snapshot_date") or "",
        "duration": "",
        "plays": int(item.get("views") or 0),
        "likes": int(item.get("likes") or 0),
        "collects": int(item.get("favorites") or 0),
        "comments": int(item.get("comments") or 0),
        "shares": int(item.get("shares") or 0),
        "fansGain": int(item.get("follows") or 0),
        **_cover_fields(cover),
    }


def _wechat_article(item: dict, cover: dict | None = None) -> dict:
    return {
        "title": item.get("title") or "",
        "date": item.get("snapshot_date") or "",
        "link": "",
        "reads": int(item.get("views") or 0),
        "likes": int(item.get("likes") or 0),
        "collects": int(item.get("favorites") or 0),
        "comments": int(item.get("comments") or 0),
        "shares": int(item.get("shares") or 0),
        "fansGain": int(item.get("follows") or 0),
        **_cover_fields(cover),
    }


class ContentCoverUpdate(BaseModel):
    platform: str
    title: str
    asset_id: str | None = ""


@router.get("/api/xhs/data")
async def xhs_data(current_user: User = Depends(get_current_user)) -> dict:
    user_id = str(current_user.id)
    syncing = _maybe_sync(user_id)
    rows = _rows(user_id, "xiaohongshu")
    covers = await resolve_covers_for_rows(user_id, "xiaohongshu", rows)
    notes = [_xhs_note(item, covers.get(normalize_title(item.get("title") or ""))) for item in rows]
    return {
        "platform": {"id": "xhs", "name": "小红书"},
        "account": {"nickname": "", "fans": _account_fans(user_id, "xiaohongshu"), "likesCollects": sum(item["likes"] + item["collects"] for item in notes)},
        "contents": notes,
        "weekSummary": {"notes": len(notes), "read": sum(item["read"] for item in notes), "likes": sum(item["likes"] for item in notes), "collects": sum(item["collects"] for item in notes)},
        "fansMetrics": None,
        "activities": [],
        "collectedAt": _collected_at(user_id),
        "syncing": syncing,
    }


@router.get("/api/douyin/data")
async def douyin_data(current_user: User = Depends(get_current_user)) -> dict:
    user_id = str(current_user.id)
    syncing = _maybe_sync(user_id)
    rows = _rows(user_id, "douyin")
    covers = await resolve_covers_for_rows(user_id, "douyin", rows)
    works = [_video(item, covers.get(normalize_title(item.get("title") or ""))) for item in rows]
    return {
        "platform": {"id": "douyin", "name": "抖音"},
        "account": {"nickname": "", "fans": _account_fans(user_id, "douyin"), "likes": sum(item["likes"] for item in works)},
        "contents": works,
        "weekSummary": {"newFans": sum(item["fansGain"] for item in works)},
        "fansMetrics": None,
        "collectedAt": _collected_at(user_id),
        "syncing": syncing,
    }


@router.get("/api/bilibili/data")
async def bilibili_data(current_user: User = Depends(get_current_user)) -> dict:
    return {
        "platform": {"id": "bilibili", "name": "B 站"},
        "account": {"nickname": "", "fans": 0, "likes": 0, "plays": 0, "statDate": ""},
        "contents": [],
        "weekSummary": {},
        "fansMetrics": None,
        "collectedAt": None,
    }


@router.get("/api/wechat/data")
async def wechat_data(current_user: User = Depends(get_current_user)) -> dict:
    user_id = str(current_user.id)
    syncing = _maybe_sync(user_id)
    rows = _rows(user_id, "wechat")
    covers = await resolve_covers_for_rows(user_id, "wechat", rows)
    articles = [_wechat_article(item, covers.get(normalize_title(item.get("title") or ""))) for item in rows]
    return {
        "platform": {"id": "wechat", "name": "公众号"},
        "account": {"nickname": "", "fans": str(_account_fans(user_id, "wechat"))},
        "contents": articles,
        "weekSummary": {"newFans": str(sum(item["fansGain"] for item in articles)), "reads": sum(item["reads"] for item in articles)},
        "fansMetrics": None,
        "collectedAt": _collected_at(user_id),
        "syncing": syncing,
    }


@router.get("/api/product-covers")
async def product_covers(current_user: User = Depends(get_current_user)) -> dict:
    del current_user
    return {"items": await list_available_product_covers()}


@router.post("/api/content/cover")
async def update_content_cover(
    body: ContentCoverUpdate,
    current_user: User = Depends(get_current_user),
) -> dict:
    try:
        updated = await set_content_cover(
            str(current_user.id),
            body.platform,
            body.title,
            body.asset_id or "",
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return {"ok": True, **updated}


@router.get("/api/{pid}/state")
async def platform_state(pid: str, current_user: User = Depends(get_current_user)) -> dict:
    return _state(str(current_user.id), pid)


@router.post("/api/{pid}/connect")
async def platform_connect(pid: str, current_user: User = Depends(get_current_user)) -> dict:
    style = _style(pid)
    user_id = str(current_user.id)
    if not style:
        return _state(user_id, pid)
    interactive_browser = style == "douyin"
    wait_seconds = 600 if interactive_browser else 300
    threading.Thread(
        target=login_and_wait,
        args=(user_id, style, wait_seconds, interactive_browser),
        daemon=True,
    ).start()
    return _state(user_id, pid)


@router.post("/api/{pid}/disconnect")
async def platform_disconnect(pid: str, current_user: User = Depends(get_current_user)) -> dict:
    style = _style(pid)
    user_id = str(current_user.id)
    if style:
        folder = account_dir(user_id, style)
        if folder.exists():
            shutil.rmtree(folder, ignore_errors=True)
        payload = load_overview(user_id)
        payload["contents"] = [item for item in payload["contents"] if item.get("platform") != style]
        payload["accounts"].pop(style, None)
        write_json(overview_path(user_id), payload)
    return _state(user_id, pid)


@router.get("/api/history")
async def history(current_user: User = Depends(get_current_user)) -> dict:
    return {"xhs": [], "douyin": [], "bilibili": [], "wechat": []}


@router.get("/api/settings")
async def settings(current_user: User = Depends(get_current_user)) -> dict:
    del current_user
    return {
        "dataDir": "data/platform_sessions",
        "sessionsDir": "data/platform_sessions",
        "dailyHour": 12,
        "dailyMinute": 0,
        "version": "assistant",
        "ai": {"configured": False, "model": "", "baseUrl": "", "interest": "", "exclude": ""},
    }


@router.get("/api/hot")
async def hot(current_user: User = Depends(get_current_user)) -> dict:
    del current_user
    return {"items": [], "fetchedAt": "", "error": "热点源还没有接上"}


@router.get("/api/hotlists")
async def hotlists(current_user: User = Depends(get_current_user)) -> dict:
    del current_user
    return {"fetchedAt": "", "xhs": {"source": "", "items": []}, "douyin": {"source": "", "items": []}, "filter": {"mode": "rule", "model": None, "error": None, "items": []}, "errors": {}}


@router.post("/api/ideas/generate")
async def ideas_generate(current_user: User = Depends(get_current_user)) -> dict:
    del current_user
    return {"ok": True, "items": []}


@router.post("/api/ideas/expand")
async def ideas_expand(current_user: User = Depends(get_current_user)) -> dict:
    del current_user
    return {"ok": True, "titles": [], "covers": [], "hook": "", "structure": []}


def _refresh_job(user_id: str) -> None:
    try:
        collected = collect_user(user_id)
        rows = collected.get("rows") or []
        if rows:
            asyncio.run(_save_rows_isolated(rows))
    except Exception as exc:  # 后台任务不能把异常抛到线程外
        app_logger.warning("运营数据后台同步失败", error=str(exc))
    finally:
        with _REFRESH_LOCK:
            _REFRESHING[user_id] = False


async def _save_rows_isolated(rows: list[dict]) -> None:
    """后台线程使用独立事件循环，必须配独立连接池。

    共享 async_session_factory 会把主循环的 asyncpg 连接带进新循环，
    触发 "attached to a different loop"，进而污染主连接池。
    """
    engine = create_async_engine(settings.async_database_url, poolclass=NullPool)
    factory = async_sessionmaker(bind=engine, expire_on_commit=False)
    try:
        async with factory() as session:
            await save_metric_rows(session, rows)
            await session.commit()
    finally:
        await engine.dispose()


@router.post("/api/refresh")
async def refresh(current_user: User = Depends(get_current_user)) -> dict:
    user_id = str(current_user.id)
    with _REFRESH_LOCK:
        if _REFRESHING.get(user_id):
            return {"ok": True, "running": True}
        _REFRESHING[user_id] = True
    threading.Thread(target=_refresh_job, args=(user_id,), daemon=True).start()
    return {"ok": True, "running": True}


@router.get("/api/refresh/status")
async def refresh_status(current_user: User = Depends(get_current_user)) -> dict:
    return {"running": bool(_REFRESHING.get(str(current_user.id)))}
