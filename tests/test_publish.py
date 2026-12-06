"""发布命令、公众号接口和平台表格的整理。不访问真实平台。"""
import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from app.graph import workflow
from app.graph.workflow import build_workflow_graph
from app.services import publish_jobs, publishing
from app.services.publish_prepare import (
    build_note_command,
    build_wechat_command,
    extract_tags,
    interpret_sau_result,
    note_body,
    resolve_public_image,
)
from app.services.platform_metrics import (
    choose_thread_id,
    load_metric_file,
    titles_match,
)


def test_publish_node_returns_before_the_browser_runs():
    import asyncio

    from app.graph.nodes.publish import publish_node

    result = asyncio.run(publish_node(
        {"node_metrics": []},
        {"configurable": {"thread_id": "user_abc", "user_id": "user"}},
    ))
    assert result["publish_status"] == "publishing"
    assert result["owner_id"] == "user"
    graph = build_workflow_graph()
    assert "publish" in graph.nodes


def test_background_publisher_writes_final_status_to_history_before_refreshing_metrics(monkeypatch):
    snapshot = SimpleNamespace(values={"article_content": "草稿", "status": "publishing"})
    published = SimpleNamespace(values={"article_content": "草稿", "status": "published"})
    saved_config = {"configurable": {"thread_id": "owner_note", "checkpoint_id": "final"}}
    outcome = {"status": "published", "publish_status": "published"}
    graph = SimpleNamespace(
        aget_state=AsyncMock(side_effect=[snapshot, published]),
        aupdate_state=AsyncMock(return_value=saved_config),
    )
    monkeypatch.setattr(workflow, "get_graph", AsyncMock(return_value=graph))
    monkeypatch.setattr(publishing, "publish_state", AsyncMock(return_value=outcome))
    history = AsyncMock()
    monkeypatch.setattr(publish_jobs, "save_thread_from_snapshot", history)

    async def refresh(user_id):
        history.assert_awaited_once_with(user_id, "owner_note", published)

    monkeypatch.setattr(publish_jobs, "_refresh_ops", refresh)
    asyncio.run(publish_jobs._run_publish("owner_note", "owner"))
    graph.aget_state.assert_awaited_with(saved_config)
    assert graph.aupdate_state.await_args.args[1] == outcome


@pytest.mark.parametrize("arrives_late", [True, False])
def test_wechat_reconciliation_updates_history_after_delayed_receipt_or_timeout(monkeypatch, arrives_late):
    from app.platforms import browser

    previous_link = "https://mp.weixin.qq.com/s/previous"
    current_link = "https://mp.weixin.qq.com/s/current"
    result = {"_wechat_check": {
        "until": 160, "title": "同名文章", "previous": [previous_link], "connection": "account-session",
    }}
    snapshot = SimpleNamespace(values={
        "owner_id": "owner", "publish_status": "verifying", "publish_result": result,
    })
    graph = SimpleNamespace(aget_state=AsyncMock(return_value=snapshot))
    monkeypatch.setattr(workflow, "get_graph", AsyncMock(return_value=graph))
    clock = [100]

    async def advance(seconds):
        clock[0] += seconds

    monkeypatch.setattr(publish_jobs, "time", SimpleNamespace(time=lambda: clock[0]))
    monkeypatch.setattr(publish_jobs.asyncio, "sleep", advance)
    checked = []

    def read_receipt(owner, title, previous, connection):
        checked.append((owner, title, previous, connection))
        if arrives_late and len(checked) == 2:
            return {"article_url": current_link, "detail": "发表记录已确认"}
        return None

    monkeypatch.setattr(browser, "run_wechat_publish_check", read_receipt)
    save = AsyncMock()
    refresh_ops = AsyncMock()
    monkeypatch.setattr(publish_jobs, "_save_publish_result", save)
    monkeypatch.setattr(publish_jobs, "_refresh_ops", refresh_ops)
    asyncio.run(publish_jobs._check_wechat_publish("owner_note", "owner"))

    assert checked == [("owner", "同名文章", {previous_link}, "account-session")] * 2
    save.assert_awaited_once()
    outcome = save.await_args.args[4]
    assert outcome["publish_status"] == ("published" if arrives_late else "unknown")
    assert outcome["publish_result"].get("article_url") == (current_link if arrives_late else None)
    assert refresh_ops.await_count == int(arrives_late)


def test_publish_node_receives_the_login_config():
    import inspect

    from langchain_core.runnables import RunnableConfig

    from app.graph.nodes.publish import publish_node

    annotation = inspect.signature(publish_node).parameters["config"].annotation
    assert annotation is RunnableConfig


def test_note_command_uses_upload_note_and_strips_trailing_tags():
    article = "今天这套很好穿。\n#睡衣 #云感"
    assert note_body(article) == "今天这套很好穿。"
    assert extract_tags(article) == ["睡衣", "云感"]
    command = build_note_command(
        "sau",
        "creator",
        "xiaohongshu",
        "云感睡衣",
        note_body(article),
        extract_tags(article),
        [Path("cover.jpg")],
    )
    assert command[:6] == ["sau", "xiaohongshu", "upload-note", "--account", "creator", "--images"]
    assert "cover.jpg" in command
    assert command[command.index("--tags") + 1] == "睡衣,云感"


def test_wechat_command_waits_for_admin_scan():
    command = build_wechat_command("sau", "creator", "标题", Path("article.md"), "摘要", Path("cover.png"), 90)
    assert command[:3] == ["sau", "wechat", "upload-article"]
    assert "--cover" in command
    assert command[command.index("--qr-timeout") + 1] == "90"


def test_sau_result_stops_retry_when_outcome_is_unclear():
    waiting = interpret_sau_result(0, "status=awaiting_admin_qr\naccess_token=secret", "")
    assert waiting["publish_status"] == "awaiting_scan"
    assert "secret" not in waiting["detail"]
    unknown = interpret_sau_result(0, "submission_unknown", "")
    assert unknown["publish_status"] == "unknown"
    failed = interpret_sau_result(1, "", "登录已过期")
    assert failed["publish_status"] == "failed"
    assert "登录已过期" in failed["publish_error"]


def test_image_url_resolves_inside_static(tmp_path):
    image = tmp_path / "images" / "generated" / "cover.jpg"
    image.parent.mkdir(parents=True)
    image.write_bytes(b"jpg")
    assert resolve_public_image("/static/images/generated/cover.jpg", tmp_path) == image
    assert resolve_public_image("/static/images/missing.jpg", tmp_path) is None


def test_publish_disabled_skips_the_command(monkeypatch):
    monkeypatch.setattr(publishing.settings, "publish_enabled", False)

    result = asyncio.run(publishing.publish_state({"content_style": "douyin", "selected_topic": "标题"}))

    assert result["publish_status"] == "skipped"
    assert result["status"] == "completed"


def test_douyin_publish_calls_upload_note(monkeypatch, tmp_path):
    image = tmp_path / "images" / "a.jpg"
    image.parent.mkdir(parents=True)
    image.write_bytes(b"jpg")
    called = {}

    async def fake_browser(user_id, style, title, note, tags, images, digest, cover, *, thread_id, on_wechat_scan=None):
        called["style"] = style
        called["tags"] = tags
        called["images"] = [str(path) for path in images]
        called["thread_id"] = thread_id
        return {"publish_status": "published", "publish_error": "", "detail": "ok"}

    monkeypatch.setattr(publishing, "static_root", lambda: tmp_path)
    monkeypatch.setattr(publishing, "publish_with_browser", fake_browser)
    monkeypatch.setattr(publishing.settings, "publish_enabled", True)
    state = {
        "content_style": "douyin",
        "selected_topic": "短标题",
        "article_content": "一句说明。\n#抖音图文",
        "post_images": [{"url": "/static/images/a.jpg", "source": "generated"}],
    }

    result = asyncio.run(publishing.publish_state(state, thread_id="user_1", user_id="user_1"))

    assert result["publish_status"] == "published"
    assert result["publish_channel"] == "browser"
    assert called["style"] == "douyin"
    assert called["thread_id"] == "user_1"
    assert str(image) in called["images"]
    assert "抖音图文" in called["tags"]


def test_wechat_official_submits_draft(monkeypatch, tmp_path):
    cover = tmp_path / "images" / "cover.png"
    body = tmp_path / "images" / "body.png"
    cover.parent.mkdir(parents=True)
    cover.write_bytes(b"png")
    body.write_bytes(b"png")
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        if request.url.path.endswith("/token"):
            return httpx.Response(200, json={"access_token": "token-1", "expires_in": 7200})
        if request.url.path.endswith("/add_material"):
            return httpx.Response(200, json={"media_id": "thumb-1"})
        if request.url.path.endswith("/uploadimg"):
            return httpx.Response(200, json={"url": "https://mmbiz.qpic.cn/body"})
        if request.url.path.endswith("/draft/add"):
            content = json.loads(request.content)["articles"][0]["content"]
            assert "一篇完整的标题" not in content
            assert "##" not in content
            assert '<strong><span style="font-size:18px;">第二段' in content
            assert '<p style="margin:0 0 16px;line-height:1.75;">' in content
            assert '<img src="https://mmbiz.qpic.cn/body">' in content
            return httpx.Response(200, json={"media_id": "draft-1"})
        if request.url.path.endswith("/freepublish/submit"):
            return httpx.Response(200, json={"errcode": 0, "errmsg": "ok", "publish_id": "100"})
        return httpx.Response(404, json={"errcode": 404, "errmsg": "missing"})

    monkeypatch.setattr(publishing, "static_root", lambda: tmp_path)
    monkeypatch.setattr(publishing.settings, "publish_enabled", True)
    monkeypatch.setattr(publishing.settings, "wechat_app_id", "wx-test")
    monkeypatch.setattr(publishing.settings, "wechat_app_secret", "secret")
    monkeypatch.setattr(publishing.settings, "wechat_author", "运营")
    state = {
        "content_style": "wechat",
        "selected_topic": "一篇完整的标题",
        "article_content": "# 一篇完整的标题\n\n第一段。\n\n## 第二段\n\n用了一周。",
        "article_meta": {"digest": "一句话摘要"},
        "post_images": [
            {"url": "/static/images/cover.png", "source": "generated"},
            {"url": "/static/images/body.png", "source": "library"},
        ],
    }

    result = asyncio.run(publishing.publish_state(
        state,
        thread_id="thread-2",
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    ))

    assert result["publish_status"] == "published"
    assert result["publish_channel"] == "wechat_api"
    assert result["publish_result"]["publish_id"] == "100"
    assert "/cgi-bin/freepublish/submit" in seen
    assert "token-1" not in str(result)


def test_metric_file_matches_a_clipped_title(tmp_path):
    table = tmp_path / "xiaohongshu.csv"
    table.write_text("标题,播放量,点赞,评论,收藏,分享,涨粉\n云感睡衣很好穿今天,12,3,1,4,0,2\n", encoding="utf-8")
    rows = load_metric_file(table)
    assert rows[0]["platform"] == "xiaohongshu"
    assert rows[0]["views"] == 12
    assert rows[0]["follows"] == 2
    selected = "云感睡衣很好穿今天这件真的很舒服啊朋友们吧"
    clipped = selected[:20]
    assert len(selected) > 20
    assert titles_match("xiaohongshu", clipped, selected)
    thread_id = choose_thread_id(
        [{"thread_id": "user_1", "selected_topic": rows[0]["title"], "updated_at": "2026-12-02"}],
        "xiaohongshu",
        rows[0]["title"],
    )
    assert thread_id == "user_1"
