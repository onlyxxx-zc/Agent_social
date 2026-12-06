"""运营数据实时同步：打开运营台就刷一次，发布完也刷一次。"""
import asyncio
import time
from datetime import datetime, timezone

STALE_SECONDS = 60

_TASKS: dict[str, asyncio.Task] = {}
_LAST: dict[str, float] = {}


def is_syncing(user_id: str) -> bool:
    task = _TASKS.get(user_id)
    return task is not None and not task.done()


def seconds_since_sync(user_id: str) -> float:
    return time.time() - _LAST.get(user_id, 0.0)


def is_stale(collected_at: str, seconds: int = STALE_SECONDS) -> bool:
    """上一次采集的时间戳太久，就该重新同步了。"""
    text = (collected_at or "").strip()
    if not text:
        return True
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return True
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - moment).total_seconds() >= seconds


def schedule_sync(user_id: str, force: bool = False, collected_at: str = "") -> bool:
    """起一个后台同步任务。返回 True 表示这次真的去采了。"""
    if is_syncing(user_id):
        return False
    if not force:
        if seconds_since_sync(user_id) < STALE_SECONDS and not is_stale(collected_at):
            return False
    _TASKS[user_id] = asyncio.create_task(_run(user_id))
    return True


async def _run(user_id: str) -> None:
    from app.core.db import async_session_factory
    from app.platforms.jobs import collect_user
    from app.services.platform_metrics import save_metric_rows

    try:
        collected = await asyncio.to_thread(collect_user, user_id)
        if collected.get("rows"):
            async with async_session_factory() as session:
                await save_metric_rows(session, collected["rows"])
                await session.commit()
        _LAST[user_id] = time.time()
    except Exception:
        return
    finally:
        _TASKS.pop(user_id, None)


async def sync_now(user_id: str) -> dict:
    """等同步跑完再返回，给手动刷新用。"""
    await _run(user_id)
    return {"synced": True}
