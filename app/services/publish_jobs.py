"""发布放到后台，接口先返回，页面再来取结果。"""
import asyncio
import time

from app.core.logger import app_logger
from app.services.thread_records import save_thread_from_snapshot

_TASKS: dict[str, asyncio.Task] = {}
_WECHAT_CHECKS: dict[str, asyncio.Task] = {}


def schedule_publish(thread_id: str, user_id: str) -> None:
    current = _TASKS.get(thread_id)
    if current is not None and not current.done():
        return
    _TASKS[thread_id] = asyncio.create_task(_run_publish(thread_id, user_id))


async def _run_publish(thread_id: str, user_id: str) -> None:
    from app.graph.workflow import get_graph
    from app.services.publishing import _pack, publish_state

    config = {"configurable": {"thread_id": thread_id, "user_id": user_id}}
    outcome = {}
    try:
        graph = await get_graph()
        snapshot = await graph.aget_state(config)
        values = dict(snapshot.values or {})
        values["owner_id"] = user_id
        loop = asyncio.get_running_loop()

        def request_wechat_scan():
            waiting = _pack("awaiting_scan", "", "browser", {
                "detail": "请用微信扫码并按提示完成管理员验证。", "needs_qr": True,
            })
            update = _save_publish_result(graph, config, user_id, thread_id, waiting)
            asyncio.run_coroutine_threadsafe(update, loop).result(timeout=15)

        outcome = await publish_state(values, thread_id=thread_id, user_id=user_id, on_wechat_scan=request_wechat_scan)
        await _save_publish_result(graph, config, user_id, thread_id, outcome)
    except Exception as exc:
        try:
            graph = await get_graph()
            await _save_publish_result(graph, config, user_id, thread_id, {
                "publish_status": "failed",
                "publish_error": str(exc)[:180],
                "status": "publish_failed",
            })
        except Exception:
            return
    finally:
        _TASKS.pop(thread_id, None)
    if outcome.get("publish_status") == "verifying":
        _schedule_wechat_check(thread_id, user_id)
    if outcome.get("publish_status") in {"published", "awaiting_scan"}:
        await _refresh_ops(user_id)


def _schedule_wechat_check(thread_id: str, user_id: str) -> None:
    if thread_id not in _WECHAT_CHECKS:
        _WECHAT_CHECKS[thread_id] = asyncio.create_task(_check_wechat_publish(thread_id, user_id))


async def resume_wechat_checks() -> None:
    from sqlalchemy import select
    from app.core.db import async_session_factory
    from app.models.workflow_thread import WorkflowThread

    async with async_session_factory() as session:
        rows = await session.execute(
            select(WorkflowThread.thread_id, WorkflowThread.user_id)
            .where(WorkflowThread.status == "publish_verifying")
        )
        for thread_id, user_id in rows:
            _schedule_wechat_check(thread_id, user_id)


async def stop_wechat_checks() -> None:
    tasks = list(_WECHAT_CHECKS.values())
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


async def cancel_wechat_check(thread_id: str) -> None:
    task = _WECHAT_CHECKS.get(thread_id)
    if task is not None:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


async def _check_wechat_publish(thread_id: str, user_id: str) -> None:
    from app.graph.workflow import get_graph
    from app.platforms.browser import run_wechat_publish_check
    from app.services.publishing import _pack

    config = {"configurable": {"thread_id": thread_id, "user_id": user_id}}
    delay = 12
    try:
        graph = await get_graph()
        while True:
            snapshot = await graph.aget_state(config)
            values = snapshot.values or {}
            if values.get("publish_status") != "verifying" or values.get("owner_id") != user_id:
                return
            check = (values.get("publish_result") or {}).get("_wechat_check") or {}
            remaining = check.get("until", 0) - time.time()
            if remaining <= 0:
                outcome = _pack("unknown", "", "browser", {
                    "detail": "自动核对暂未确认发表，请到公众号发表记录查看。",
                })
                await _save_publish_result(graph, config, user_id, thread_id, outcome)
                return

            await asyncio.sleep(min(delay, remaining))
            delay = min(delay * 2, 45)
            remaining = check["until"] - time.time()
            if remaining <= 0:
                continue
            try:
                receipt = await asyncio.wait_for(
                    asyncio.to_thread(
                        run_wechat_publish_check, user_id, check["title"], set(check["previous"]), check["connection"],
                    ),
                    timeout=remaining,
                )
            except Exception:
                # 账号离线或平台暂不可读，留给下一次核对。
                continue
            if receipt is None:
                continue

            latest = await graph.aget_state(config)
            latest_values = latest.values or {}
            latest_result = latest_values.get("publish_result") or {}
            if latest_values.get("publish_status") != "verifying" or latest_result.get("_wechat_check") != check:
                return
            outcome = _pack("published", "", "browser", {
                "detail": receipt["detail"],
                "article_url": receipt["article_url"],
            })
            await _save_publish_result(graph, config, user_id, thread_id, outcome)
            await _refresh_ops(user_id)
            return
    except Exception as exc:
        app_logger.warning("公众号发表核对任务中断", thread_id=thread_id, error=str(exc))
    finally:
        _WECHAT_CHECKS.pop(thread_id, None)


async def _save_publish_result(graph, config: dict, user_id: str, thread_id: str, outcome: dict) -> None:
    checkpoint = await graph.aupdate_state(config, outcome, as_node="publish")
    # Fall back to lazy index sync if the index is unavailable; the platform
    # receipt is already stored and this must not mark the publish as failed.
    try:
        snapshot = await graph.aget_state(checkpoint)
        await save_thread_from_snapshot(user_id, thread_id, snapshot)
    except Exception as exc:
        app_logger.warning("发布结果已保存，历史状态写入失败", thread_id=thread_id, error=str(exc))


async def _refresh_ops(user_id: str) -> None:
    """发布完顺手把运营数据刷一遍，免得运营台还停在发布前。"""
    from app.services.ops_sync import sync_now

    try:
        await sync_now(user_id)
    except Exception:
        return
