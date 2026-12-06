"""核对后重发的接口约束。用内存图替身，不启动发布任务。"""
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1 import workflow


@pytest.fixture
def publish_api(monkeypatch):
    user = SimpleNamespace(id="00000000-0000-4000-8000-000000000090")
    thread_id = f"{user.id}_note"
    values = {
        "content_style": "douyin",
        "article_content": "原稿",
        "image_urls": ["/static/cover.png"],
        "status": "publish_unknown",
        "publish_status": "unknown",
    }
    snapshot = SimpleNamespace(values=values, next=(), tasks=())

    async def apply(_config, update, *, as_node):
        assert as_node == "publish"
        values.update(update)

    graph = SimpleNamespace(aget_state=AsyncMock(return_value=snapshot), aupdate_state=AsyncMock(side_effect=apply))
    schedule = Mock()
    monkeypatch.setattr(workflow, "get_graph", AsyncMock(return_value=graph))
    monkeypatch.setattr(workflow, "_remember_thread", AsyncMock())
    monkeypatch.setattr(workflow, "schedule_publish", schedule)
    app = FastAPI()
    app.include_router(workflow.router)
    app.dependency_overrides[workflow.get_current_user] = lambda: user
    with TestClient(app) as client:
        yield client, f"/workflow/publish/{thread_id}", values, graph, schedule


def test_unknown_douyin_requires_confirmation_and_only_schedules_once(publish_api):
    client, url, values, graph, schedule = publish_api
    assert client.post(url).status_code == 409
    assert client.post(url, json={"confirmed_not_published": "true"}).status_code == 422
    graph.aupdate_state.assert_not_called()

    result = client.post(url, json={"confirmed_not_published": True})
    assert result.status_code == 200
    assert result.json()["result"]["publish_status"] == "publishing"
    assert values["article_content"] == "原稿"
    assert values["image_urls"] == ["/static/cover.png"]

    assert client.post(url, json={"confirmed_not_published": True}).status_code == 409
    graph.aupdate_state.assert_awaited_once()
    schedule.assert_called_once()


@pytest.mark.parametrize(
    ("platform", "status"),
    [("douyin", "published"), ("wechat", "awaiting_scan"), ("wechat", "verifying"), ("xiaohongshu", "unknown"), ("douyin", "failed")],
)
def test_confirmation_cannot_override_other_states(publish_api, platform, status):
    client, url, values, graph, schedule = publish_api
    values.update(content_style=platform, publish_status=status)

    assert client.post(url, json={"confirmed_not_published": True}).status_code == 409
    graph.aupdate_state.assert_not_called()
    schedule.assert_not_called()


def test_failed_note_can_still_retry_without_confirmation(publish_api):
    client, url, values, graph, schedule = publish_api
    values["publish_status"] = "failed"
    assert client.post(url, json={}).status_code == 200
    graph.aupdate_state.assert_awaited_once()
    schedule.assert_called_once()
