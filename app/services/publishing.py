"""审图通过后发布。图文走本仓浏览器；公众号有认证凭证时走官方接口。"""
import asyncio
import time
from pathlib import Path

import httpx

from app.core.config import settings
from app.services.publish_prepare import (
    BODY_LIMITS,
    TITLE_LIMITS,
    clip_note,
    collect_images,
    digest_text,
    extract_tags,
    markdown_to_html,
    note_body,
    plain_note,
)
from app.services.wechat_official import WeChatApiError, publish_article

WECHAT_PUBLISH_CHECK_SECONDS = 360

_WORKFLOW_STATUS = {
    "published": "published",
    "awaiting_scan": "awaiting_scan",
    "verifying": "publish_verifying",
    "unknown": "publish_unknown",
    "failed": "publish_failed",
    "skipped": "completed",
}


class PublishError(RuntimeError):
    pass


def static_root() -> Path:
    return Path(__file__).resolve().parents[2] / "static"


def publish_cache() -> Path:
    """素材库的图在数据库里，发布前落到这里给浏览器选。"""
    return static_root().parent / ".publish_cache"


def _style(state: dict) -> str:
    style = state.get("content_style") or "xiaohongshu"
    if style not in TITLE_LIMITS:
        return "xiaohongshu"
    return style


def _qr_wait() -> int:
    return max(180, int(settings.sau_qr_timeout_seconds or 90))


def _pack(status: str, error: str, channel: str, result: dict) -> dict:
    return {
        "publish_status": status,
        "publish_error": error,
        "publish_channel": channel,
        "publish_result": result,
        "status": _WORKFLOW_STATUS.get(status, "publish_failed"),
        "error": error if status == "failed" else "",
    }


async def _publish_official(state: dict, client: httpx.AsyncClient | None) -> dict:
    images = collect_images(state, static_root(), publish_cache())
    if not images:
        raise PublishError("公众号发表需要一张封面")
    article = state.get("article_content") or ""
    title = note_title(state, "wechat")
    html = markdown_to_html(article, title)
    if not html.strip():
        raise PublishError("正文是空的")
    digest = digest_text(article, state.get("article_meta"))
    author = (settings.wechat_author or "").strip()[:8]
    cover = images[0]
    body = [(path.name, path.read_bytes()) for path in images[1:]]
    own_client = client is None
    http = client or httpx.AsyncClient(timeout=30)
    try:
        posted = await publish_article(
            http,
            appid=settings.wechat_app_id.strip(),
            secret=settings.wechat_app_secret.strip(),
            title=title,
            author=author,
            digest=digest,
            content_html=html,
            cover_name=cover.name,
            cover_bytes=cover.read_bytes(),
            body_images=body,
        )
    except WeChatApiError as exc:
        raise PublishError(str(exc)) from exc
    finally:
        if own_client:
            await http.aclose()
    return _pack("published", "", "wechat_api", {
        "publish_id": posted.get("publish_id") or "",
        "media_id": posted.get("media_id") or "",
        "detail": "已提交公众号发表",
    })


def note_title(state: dict, style: str) -> str:
    title = (state.get("selected_topic") or "").strip() or "未命名"
    return title if len(title) <= TITLE_LIMITS[style] else title[:TITLE_LIMITS[style]]


async def publish_with_browser(user_id: str, style: str, title: str, note: str, tags: list[str], images: list[Path], digest: str, cover: Path | None, *, thread_id: str = "", on_wechat_scan=None) -> dict:
    from app.platforms.browser import run_publish

    image_paths = [str(path) for path in images]
    cover_path = str(cover) if cover is not None else (image_paths[0] if image_paths else None)
    browser_options = {"thread_id": thread_id} if style == "douyin" and thread_id else {}
    if style == "wechat" and on_wechat_scan is not None:
        browser_options["on_wechat_scan"] = on_wechat_scan
    try:
        parsed = await asyncio.to_thread(
            run_publish,
            user_id,
            style,
            title,
            note,
            tags,
            image_paths,
            digest,
            cover_path,
            _qr_wait(),
            **browser_options,
        )
    except RuntimeError as exc:
        raise PublishError(str(exc)) from exc
    except Exception as exc:
        message = str(exc).split("Call log", 1)[0].strip()
        if "Timeout" in message:
            first = message.splitlines()[0].strip() if message else "超时"
            message = f"发布页没有在预期时间内完成（{first}）"
        if "Executable doesn't exist" in message or "playwright" in message.lower():
            raise PublishError("没有找到可用的浏览器，扫码和发布都打不开。") from exc
        raise PublishError(f"发布没有完成：{message}") from exc
    return parsed


async def _publish_with_browser(state: dict, style: str, user_id: str, thread_id: str = "", on_wechat_scan=None) -> dict:
    images = collect_images(state, static_root(), publish_cache())
    article = state.get("article_content") or ""
    title = note_title(state, style)
    if not user_id:
        raise PublishError("没有对上当前账号，请重新登录本系统后再发布")
    if not images:
        raise PublishError("发布需要至少一张图片")
    tags = extract_tags(article)
    note = article if style == "wechat" else note_body(article) or title
    limit = BODY_LIMITS.get(style)
    if limit:
        note = plain_note(note)
        # 话题也要算进正文字数，先给它留出位置
        note = clip_note(note, limit, reserve=sum(len(tag) + 2 for tag in tags))
    parsed = await publish_with_browser(
        user_id,
        style,
        title,
        note,
        tags,
        images,
        digest_text(article, state.get("article_meta")),
        images[0],
        thread_id=thread_id,
        on_wechat_scan=on_wechat_scan,
    )
    if style == "wechat" and parsed["publish_status"] == "unknown" and "history_before" in parsed and parsed.get("connection"):
        return _pack("verifying", "", "browser", {
            "detail": "未收到即时回执，正在自动查阅公众号发表记录。",
            "_wechat_check": {
                "previous": parsed["history_before"],
                "connection": parsed["connection"],
                "title": title,
                "until": time.time() + WECHAT_PUBLISH_CHECK_SECONDS,
            },
        })
    return _pack(parsed["publish_status"], parsed["publish_error"], "browser", {
        "detail": parsed.get("detail") or "",
        "needs_qr": parsed["publish_status"] == "awaiting_scan",
        **({"article_url": parsed["article_url"]} if parsed.get("article_url") else {}),
    })


async def publish_state(state: dict, thread_id: str = "", user_id: str = "", client: httpx.AsyncClient | None = None, *, on_wechat_scan=None) -> dict:
    if not settings.publish_enabled:
        return _pack("skipped", "", "", {})
    style = _style(state)
    official = style == "wechat" and bool((settings.wechat_app_id or "").strip()) and bool((settings.wechat_app_secret or "").strip())
    channel = "wechat_api" if official else "browser"
    try:
        if official:
            return await _publish_official(state, client)
        return await _publish_with_browser(state, style, user_id, thread_id, on_wechat_scan)
    except PublishError as exc:
        return _pack("failed", str(exc), channel, {})
    except Exception as exc:
        return _pack("failed", f"发布没有完成：{exc}", channel, {})
