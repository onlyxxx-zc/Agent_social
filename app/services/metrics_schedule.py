"""每天固定时刻导入一次平台数据。手动导入不经过这里。"""
import asyncio
from datetime import datetime, timedelta

from app.core.config import settings
from app.core.logger import app_logger

_task: asyncio.Task | None = None
_stop: asyncio.Event | None = None


def _seconds_until(hour: int) -> float:
    now = datetime.now()
    target = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return (target - now).total_seconds()


async def _loop() -> None:
    from app.core.db import async_session_factory
    from app.platforms.jobs import collect_all
    from app.services.platform_metrics import import_platform_metrics, save_metric_rows

    hour = min(23, max(0, int(settings.metrics_import_hour)))
    while _stop is not None and not _stop.is_set():
        try:
            await asyncio.wait_for(_stop.wait(), timeout=_seconds_until(hour))
            return
        except asyncio.TimeoutError:
            pass
        try:
            collected = await asyncio.to_thread(collect_all)
            rows = [item for _user, payload in collected for item in payload["rows"]]
            async with async_session_factory() as session:
                matched = await save_metric_rows(session, rows)
                await session.commit()
            files = await import_platform_metrics()
            app_logger.info(
                f"运营数据已刷新 {len(rows)} 条，表格导入 {files['rows']} 条",
                rows=len(rows),
                matched=matched,
            )
        except Exception as exc:
            app_logger.error(f"平台数据导入失败: {exc}", error=str(exc))


def start_metrics_schedule() -> asyncio.Task | None:
    global _task, _stop
    if not settings.metrics_import_enabled:
        return None
    _stop = asyncio.Event()
    _task = asyncio.create_task(_loop())
    return _task


async def stop_metrics_schedule() -> None:
    global _task, _stop
    if _stop is not None:
        _stop.set()
    task = _task
    _task = None
    _stop = None
    if task is None:
        return
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
