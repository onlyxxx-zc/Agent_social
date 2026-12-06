"""运营台：总览、内容、复盘，以及从已登录的创作者后台刷新。"""
from fastapi import APIRouter, Depends, HTTPException, status

from app.core.logger import app_logger
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.platforms.jobs import list_contents, review, summarize
from app.services.content_covers import cover_key, resolve_covers_for_mixed_rows
from app.services.ops_sync import is_syncing, schedule_sync, sync_now
from app.services.platform_metrics import import_platform_metrics

router = APIRouter(prefix="/ops", tags=["Ops"])


@router.get("/overview")
async def overview(current_user: User = Depends(get_current_user)) -> dict:
    return summarize(str(current_user.id))


@router.get("/contents")
async def contents(days: int = 30, current_user: User = Depends(get_current_user)) -> dict:
    window = min(90, max(1, days))
    user_id = str(current_user.id)
    rows = list_contents(user_id, window)
    covers = await resolve_covers_for_mixed_rows(user_id, rows)
    enriched = []
    for item in rows:
        hit = covers.get(cover_key(item.get("platform") or "", item.get("title") or ""))
        enriched.append({
            **item,
            "cover": hit["url"] if hit else None,
            "cover_asset_id": hit["asset_id"] if hit else "",
            "cover_product_name": hit["product_name"] if hit else "",
        })
    return {"days": window, "contents": enriched}


@router.get("/review")
async def review_recent(days: int = 7, current_user: User = Depends(get_current_user)) -> dict:
    window = min(30, max(1, days))
    return review(str(current_user.id), window)


@router.post("/refresh")
async def refresh(current_user: User = Depends(get_current_user)) -> dict:
    user_id = str(current_user.id)
    try:
        await sync_now(user_id)
        files = await import_platform_metrics()
    except Exception as exc:
        app_logger.error(f"运营数据采集失败: {exc}", error=str(exc))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"刷新运营数据失败: {exc}")
    overview = summarize(user_id)
    return {
        "rows": overview["contents"],
        "matched": 0,
        "imported": files["rows"],
        "overview": overview,
    }


@router.post("/sync")
async def sync(current_user: User = Depends(get_current_user)) -> dict:
    """实时同步：立刻在后台采一次，接口不阻塞。"""
    user_id = str(current_user.id)
    overview = summarize(user_id)
    started = schedule_sync(user_id, force=True, collected_at=overview.get("collected_at") or "")
    return {"started": started, "syncing": is_syncing(user_id), "collected_at": overview.get("collected_at") or ""}
