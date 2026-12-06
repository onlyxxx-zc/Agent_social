"""笔记记录：从工作流快照取值，按平台和产品分组，并在数据库里增删改查。"""
import asyncio
import selectors
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import delete, select, text

from app.core.db import async_session_factory, engine, migrate_workflow_thread_columns
from app.models.workflow_thread import WorkflowThread
from app.services.thread_records import (
    group_thread_records,
    ids_to_sync,
    row_to_record,
    snapshot_thread_fields,
    upsert_workflow_thread,
    user_id_from_thread,
)


def _run(coro):
    return asyncio.run(
        coro,
        loop_factory=lambda: asyncio.SelectorEventLoop(selectors.SelectSelector()),
    )


class _Interrupt:
    def __init__(self, value):
        self.value = value


class _Task:
    def __init__(self, values=None, interrupts=None):
        self.interrupts = interrupts or []
        self.state = SimpleNamespace(values=values) if values is not None else None


class _Snapshot:
    def __init__(self, values, tasks=(), next_=(), created_at=None):
        self.values = values
        self.tasks = tasks
        self.next = next_
        self.created_at = created_at


def test_paused_topic_selection_uses_subgraph_status():
    snapshot = _Snapshot(
        {
            "status": "started",
            "topic_direction": "云感睡衣套装",
            "product_name": "云感睡衣套装",
            "content_style": "xiaohongshu",
            "selected_topic": "",
            "generated_topics": [],
        },
        tasks=[
            _Task(
                values={
                    "status": "topics_generated",
                    "generated_topics": ["甲", "乙"],
                    "selected_topic": "",
                },
                interrupts=[_Interrupt({"action_required": "select_topic"})],
            )
        ],
        next_=["topic_selection"],
        created_at=datetime(2026, 11, 28, 8, 0, tzinfo=timezone.utc),
    )

    fields = snapshot_thread_fields(snapshot)

    assert fields["status"] == "topics_generated"
    assert fields["is_completed"] is False
    assert fields["selected_topic"] == ""
    assert fields["product_name"] == "云感睡衣套装"
    assert fields["content_style"] == "xiaohongshu"
    assert fields["created_at"].startswith("2026-11-28T08:00:00")


def test_completed_snapshot_stays_completed():
    snapshot = _Snapshot(
        {
            "status": "completed",
            "selected_topic": "产后妈妈必看！云感睡衣绝了",
            "topic_direction": "云感睡衣套装",
            "content_style": "xiaohongshu",
        }
    )

    fields = snapshot_thread_fields(snapshot)

    assert fields["status"] == "completed"
    assert fields["is_completed"] is True
    assert fields["selected_topic"] == "产后妈妈必看！云感睡衣绝了"


def test_missing_style_counts_as_xiaohongshu():
    snapshot = _Snapshot(
        {
            "status": "completed",
            "topic_direction": "浅烘咖啡豆",
            "content_style": None,
            "selected_topic": "打工人手冲",
        }
    )

    assert snapshot_thread_fields(snapshot)["content_style"] == "xiaohongshu"


def test_publish_failure_without_a_note_is_not_indexed():
    snapshot = _Snapshot({
        "status": "publish_failed",
        "publish_status": "failed",
        "publish_error": "missing draft",
    })

    assert snapshot_thread_fields(snapshot) is None


def test_legacy_note_with_only_an_article_is_still_indexed():
    snapshot = _Snapshot({
        "status": "publish_failed",
        "publish_status": "failed",
        "article_content": "原有笔记正文",
    })

    assert snapshot_thread_fields(snapshot)["status"] == "publish_failed"


def test_user_id_is_the_prefix_before_the_thread_uuid():
    thread_id = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee_ffffffff-1111-2222-3333-444444444444"
    assert user_id_from_thread(thread_id) == "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"


def test_group_by_platform_then_product_and_keep_empty_platforms():
    records = [
        _record("a", "云感睡衣套装", "xiaohongshu", "2026-11-27T10:00:00+00:00"),
        _record("b", "云感睡衣套装", "xiaohongshu", "2026-11-28T10:00:00+00:00"),
        _record("c", "浅烘咖啡豆", "xiaohongshu", "2026-11-28T12:00:00+00:00"),
        _record("d", "云感睡衣套装", "wechat", "2026-11-28T09:00:00+00:00"),
        _record("e", "浅烘咖啡豆", "douyin", "2026-11-28T08:00:00+00:00"),
        _record("f", "登机行李箱", "", "2026-11-26T08:00:00+00:00"),
        _record("g", "", "xiaohongshu", "2026-11-25T08:00:00+00:00"),
    ]

    platforms = group_thread_records(records)

    assert [item["content_style"] for item in platforms] == ["xiaohongshu", "douyin", "wechat"]
    xiaohongshu, douyin, wechat = platforms
    assert xiaohongshu["total"] == 5
    assert [item["product_name"] for item in xiaohongshu["products"]] == [
        "浅烘咖啡豆",
        "云感睡衣套装",
        "登机行李箱",
        "未命名",
    ]
    pajama = xiaohongshu["products"][1]
    assert [item["thread_id"] for item in pajama["threads"]] == ["b", "a"]
    assert douyin["total"] == 1
    assert douyin["products"][0]["product_name"] == "浅烘咖啡豆"
    assert wechat["total"] == 1
    assert wechat["products"][0]["threads"][0]["thread_id"] == "d"


def test_history_sync_includes_finished_drafts_with_pending_platform_results():
    existing = {
        "done": (True, "published"),
        "open": (False, "topics_generated"),
        "submitting": (True, "publishing"),
        "scanning": (True, "awaiting_scan"),
    }
    assert ids_to_sync(existing, ["done", "open", "new", "submitting", "scanning"]) == [
        "open", "new", "submitting", "scanning"
    ]


def test_workflow_thread_crud_round_trip():
    user_id = "00000000-0000-4000-8000-000000000099"
    other_id = "00000000-0000-4000-8000-000000000098"
    thread_id = f"{user_id}_crud"
    _run(_crud_round_trip(user_id, other_id, thread_id))


def test_legacy_index_accepts_long_fields_after_migration():
    _run(_check_thread_column_migration())


async def _check_thread_column_migration():
    old = {"thread_id": "existing-note", "product_name": "旧商品", "selected_topic": "旧选题"}
    new = {"thread_id": "x" * 110, "product_name": "长" * 201, "selected_topic": "题" * 501}
    insert = text("INSERT INTO workflow_threads VALUES (:thread_id, :product_name, :selected_topic)")
    try:
        async with engine.begin() as conn:
            await conn.exec_driver_sql("""
                CREATE TEMP TABLE workflow_threads (
                    thread_id varchar(80) PRIMARY KEY,
                    product_name varchar(200) NOT NULL,
                    selected_topic varchar(500) NOT NULL
                ) ON COMMIT DROP
            """)
            await conn.execute(insert, old)
            await migrate_workflow_thread_columns(conn)
            await conn.execute(insert, new)
            await migrate_workflow_thread_columns(conn)
            rows = (await conn.exec_driver_sql(
                "SELECT thread_id, product_name, selected_topic FROM workflow_threads ORDER BY thread_id"
            )).mappings().all()
            assert [dict(row) for row in rows] == [old, new]
    finally:
        await engine.dispose()


def _record(thread_id, product_name, content_style, created_at):
    return {
        "thread_id": thread_id,
        "product_name": product_name,
        "topic_direction": product_name,
        "content_style": content_style,
        "selected_topic": "",
        "status": "topics_generated",
        "is_completed": False,
        "created_at": created_at,
    }


async def _crud_round_trip(user_id, other_id, thread_id):
    async with engine.begin() as conn:
        await conn.run_sync(WorkflowThread.__table__.create, checkfirst=True)

    created_at = datetime(2026, 11, 28, 8, 0, tzinfo=timezone.utc)
    try:
        async with async_session_factory() as session:
            await session.execute(delete(WorkflowThread).where(WorkflowThread.thread_id == thread_id))
            await upsert_workflow_thread(
                session,
                user_id=user_id,
                thread_id=thread_id,
                fields={
                    "product_name": "云感睡衣套装",
                    "content_style": "xiaohongshu",
                    "selected_topic": "",
                    "status": "topics_generated",
                    "is_completed": False,
                    "created_at": created_at.isoformat(),
                },
            )
            await session.commit()

        async with async_session_factory() as session:
            rows = (await session.execute(
                select(WorkflowThread).where(WorkflowThread.user_id == user_id)
            )).scalars().all()
            assert [row.thread_id for row in rows if row.thread_id == thread_id] == [thread_id]
            await upsert_workflow_thread(
                session,
                user_id=user_id,
                thread_id=thread_id,
                fields={
                    "product_name": "",
                    "content_style": "xiaohongshu",
                    "selected_topic": "产后妈妈必看！云感睡衣绝了",
                    "status": "completed",
                    "is_completed": True,
                    "created_at": (created_at + timedelta(hours=1)).isoformat(),
                },
            )
            await session.commit()

        async with async_session_factory() as session:
            row = await session.get(WorkflowThread, thread_id)
            record = row_to_record(row)
            assert record["status"] == "completed"
            assert record["is_completed"] is True
            assert record["selected_topic"] == "产后妈妈必看！云感睡衣绝了"
            assert record["product_name"] == "云感睡衣套装"
            assert record["topic_direction"] == "云感睡衣套装"
            assert record["created_at"].startswith("2026-11-28T08:00:00")
            hidden = (await session.execute(
                select(WorkflowThread).where(WorkflowThread.user_id == other_id)
            )).scalars().all()
            assert thread_id not in [item.thread_id for item in hidden]
            with pytest.raises(PermissionError):
                await upsert_workflow_thread(
                    session,
                    user_id=other_id,
                    thread_id=thread_id,
                    fields={
                        "product_name": "别人的产品",
                        "content_style": "douyin",
                        "selected_topic": "",
                        "status": "started",
                        "is_completed": False,
                        "created_at": created_at.isoformat(),
                    },
                )
            await session.delete(row)
            await session.commit()

        async with async_session_factory() as session:
            assert await session.get(WorkflowThread, thread_id) is None
    finally:
        try:
            async with async_session_factory() as session:
                await session.execute(delete(WorkflowThread).where(WorkflowThread.thread_id == thread_id))
                await session.commit()
        finally:
            await engine.dispose()
