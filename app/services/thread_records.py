"""笔记记录的读写。列表按平台，再按产品名分组。"""
from datetime import datetime, timezone

import psycopg
from sqlalchemy import select

from app.core.config import settings
from app.core.db import async_session_factory
from app.models.workflow_thread import WorkflowThread

PLATFORM_ORDER = ("xiaohongshu", "douyin", "wechat")


def normalize_style(value) -> str:
    if value in PLATFORM_ORDER:
        return value
    return "xiaohongshu"


def user_id_from_thread(thread_id: str) -> str:
    user_id, separator, _rest = (thread_id or "").partition("_")
    if not separator:
        return ""
    return user_id


def ids_to_sync(existing: dict[str, tuple[bool, str]], checkpoint_ids: list[str]) -> list[str]:
    """创作完成后，发布和扫码的状态仍可能在后台变化。"""
    needed = []
    for thread_id in checkpoint_ids:
        completed, status = existing.get(thread_id, (False, ""))
        if not completed or status in {"publishing", "awaiting_scan", "publish_verifying"}:
            needed.append(thread_id)
    return needed


def _as_datetime(value) -> datetime:
    if isinstance(value, datetime):
        moment = value
    elif value:
        moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    else:
        moment = datetime.now(timezone.utc)
    if moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)
    return moment


def _as_utc_iso(value) -> str | None:
    if value is None or value == "":
        return None
    return _as_datetime(value).astimezone(timezone.utc).isoformat()


def _created_sort_value(record: dict) -> float:
    raw = record.get("created_at")
    if not raw:
        return float("-inf")
    try:
        return _as_datetime(raw).timestamp()
    except ValueError:
        return float("-inf")


def snapshot_thread_fields(snapshot) -> dict | None:
    """父图停在选题子图时，状态和选题还在子图里。列表要读合并后的结果。"""
    from app.api.v1.workflow import extract_interrupt_info, merge_inflight_subgraph_values

    values = merge_inflight_subgraph_values(snapshot)
    next_nodes = list(getattr(snapshot, "next", None) or [])
    interrupt = extract_interrupt_info(snapshot)
    product_name = (values.get("product_name") or values.get("topic_direction") or "").strip()
    selected_topic = (values.get("selected_topic") or "").strip()
    # 单独写入发布状态可能留下只有错误信息的 checkpoint，它不是一条笔记。
    if not (
        product_name or selected_topic or values.get("generated_topics")
        or values.get("article_content") or values.get("image_urls") or values.get("post_images")
    ):
        return None
    return {
        "product_name": product_name,
        "content_style": normalize_style(values.get("content_style")),
        "selected_topic": selected_topic,
        "status": values.get("status") or "unknown",
        "is_completed": len(next_nodes) == 0 and not interrupt,
        "created_at": _as_utc_iso(getattr(snapshot, "created_at", None)),
    }


def row_to_record(row: WorkflowThread) -> dict:
    product_name = row.product_name or ""
    return {
        "thread_id": row.thread_id,
        "product_name": product_name,
        "topic_direction": product_name,
        "content_style": normalize_style(row.content_style),
        "selected_topic": row.selected_topic or "",
        "status": row.status or "",
        "is_completed": bool(row.is_completed),
        "created_at": _as_utc_iso(row.created_at),
    }


def thread_info_payload(record: dict) -> dict:
    product_name = (record.get("topic_direction") or record.get("product_name") or "").strip()
    return {
        "thread_id": record["thread_id"],
        "topic_direction": product_name,
        "selected_topic": record.get("selected_topic") or "",
        "status": record.get("status") or "",
        "is_completed": bool(record.get("is_completed")),
        "created_at": record.get("created_at"),
        "content_style": normalize_style(record.get("content_style")),
    }


def group_thread_records(records: list[dict]) -> list[dict]:
    buckets = {style: {} for style in PLATFORM_ORDER}
    for record in records:
        style = normalize_style(record.get("content_style"))
        product_name = (record.get("product_name") or record.get("topic_direction") or "").strip() or "未命名"
        buckets[style].setdefault(product_name, []).append(record)

    platforms = []
    for style in PLATFORM_ORDER:
        products = []
        for product_name, items in buckets[style].items():
            ordered = sorted(items, key=_created_sort_value, reverse=True)
            products.append({"product_name": product_name, "threads": ordered})
        products.sort(key=lambda item: _created_sort_value(item["threads"][0]), reverse=True)
        platforms.append({
            "content_style": style,
            "total": sum(len(item["threads"]) for item in products),
            "products": products,
        })
    return platforms


async def upsert_workflow_thread(session, *, user_id: str, thread_id: str, fields: dict) -> WorkflowThread:
    user_id = str(user_id)
    row = await session.get(WorkflowThread, thread_id)
    if row is not None and row.user_id != user_id:
        raise PermissionError("无权修改此笔记")

    now = datetime.now(timezone.utc)
    style = normalize_style(fields.get("content_style"))
    if row is None:
        row = WorkflowThread(
            thread_id=thread_id,
            user_id=user_id,
            product_name=(fields.get("product_name") or "").strip(),
            content_style=style,
            selected_topic=(fields.get("selected_topic") or "").strip(),
            status=fields.get("status") or "unknown",
            is_completed=bool(fields.get("is_completed")),
            created_at=_as_datetime(fields.get("created_at")),
            updated_at=now,
        )
        session.add(row)
        return row

    product_name = (fields.get("product_name") or "").strip()
    if product_name:
        row.product_name = product_name
    row.content_style = style
    selected_topic = (fields.get("selected_topic") or "").strip()
    if selected_topic:
        row.selected_topic = selected_topic
    if fields.get("status"):
        row.status = fields["status"]
    row.is_completed = bool(fields.get("is_completed"))
    row.updated_at = now
    return row


async def list_checkpoint_thread_ids(user_id: str) -> list[str]:
    prefix = f"{user_id}_%"
    async with await psycopg.AsyncConnection.connect(settings.postgres_uri, autocommit=True) as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                """
                SELECT DISTINCT thread_id
                FROM checkpoints
                WHERE checkpoint_ns = '' AND thread_id LIKE %s
                """,
                (prefix,),
            )
            rows = await cur.fetchall()
    return [row[0] for row in rows]


async def distinct_checkpoint_user_ids() -> list[str]:
    async with await psycopg.AsyncConnection.connect(settings.postgres_uri, autocommit=True) as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "SELECT DISTINCT thread_id FROM checkpoints WHERE checkpoint_ns = ''"
            )
            rows = await cur.fetchall()
    users = []
    seen = set()
    for (thread_id,) in rows:
        user_id = user_id_from_thread(thread_id)
        if user_id and user_id not in seen:
            seen.add(user_id)
            users.append(user_id)
    return users


async def _read_snapshot(graph, thread_id: str):
    try:
        return await graph.aget_state(
            {"configurable": {"thread_id": thread_id}},
            subgraphs=True,
        )
    except Exception:
        return None


async def sync_workflow_threads(user_id: str, graph) -> list[dict]:
    user_id = str(user_id)
    checkpoint_ids = await list_checkpoint_thread_ids(user_id)
    async with async_session_factory() as session:
        result = await session.execute(
            select(WorkflowThread).where(WorkflowThread.user_id == user_id)
        )
        rows = list(result.scalars().all())
        existing = {row.thread_id: (bool(row.is_completed), row.status) for row in rows}
        for thread_id in ids_to_sync(existing, checkpoint_ids):
            snapshot = await _read_snapshot(graph, thread_id)
            if snapshot is None or not getattr(snapshot, "values", None):
                continue
            fields = snapshot_thread_fields(snapshot)
            if fields is None:
                continue
            await upsert_workflow_thread(
                session,
                user_id=user_id,
                thread_id=thread_id,
                fields=fields,
            )
        await session.commit()
        result = await session.execute(
            select(WorkflowThread).where(WorkflowThread.user_id == user_id)
        )
        stored = list(result.scalars().all())
    records = [row_to_record(row) for row in stored]
    records.sort(key=_created_sort_value, reverse=True)
    return records


async def sync_existing_workflow_threads(graph) -> int:
    total = 0
    for user_id in await distinct_checkpoint_user_ids():
        records = await sync_workflow_threads(user_id, graph)
        total += len(records)
    return total


async def save_thread_from_snapshot(user_id: str, thread_id: str, snapshot) -> None:
    if snapshot is None or not thread_id:
        return
    fields = snapshot_thread_fields(snapshot)
    if fields is None:
        return
    async with async_session_factory() as session:
        await upsert_workflow_thread(
            session,
            user_id=str(user_id),
            thread_id=thread_id,
            fields=fields,
        )
        await session.commit()


async def delete_workflow_thread(user_id: str, thread_id: str) -> None:
    async with async_session_factory() as session:
        row = await session.get(WorkflowThread, thread_id)
        if row is None:
            return
        if row.user_id != str(user_id):
            raise PermissionError("无权删除此笔记")
        await session.delete(row)
        await session.commit()
