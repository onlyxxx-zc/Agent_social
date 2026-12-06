"""微信公众号官方草稿、发表和昨日图文阅读。只使用已配置的 AppID。"""
import html
from pathlib import Path

import httpx

TOKEN_URL = "https://api.weixin.qq.com/cgi-bin/token"
MATERIAL_URL = "https://api.weixin.qq.com/cgi-bin/material/add_material"
UPLOAD_IMG_URL = "https://api.weixin.qq.com/cgi-bin/media/uploadimg"
DRAFT_URL = "https://api.weixin.qq.com/cgi-bin/draft/add"
PUBLISH_URL = "https://api.weixin.qq.com/cgi-bin/freepublish/submit"
SUMMARY_URL = "https://api.weixin.qq.com/datacube/getarticlesummary"


class WeChatApiError(RuntimeError):
    pass


def _media_type(name: str) -> str:
    suffix = Path(name).suffix.lower()
    if suffix == ".png":
        return "image/png"
    if suffix == ".gif":
        return "image/gif"
    return "image/jpeg"


def _require_ok(data, action: str) -> dict:
    if not isinstance(data, dict):
        raise WeChatApiError(f"{action}没有返回结果")
    errcode = data.get("errcode") or 0
    if errcode != 0:
        message = data.get("errmsg") or f"{action}失败"
        raise WeChatApiError(f"{message}（{errcode}）")
    return data


async def access_token(client: httpx.AsyncClient, appid: str, secret: str) -> str:
    response = await client.get(TOKEN_URL, params={
        "grant_type": "client_credential",
        "appid": appid,
        "secret": secret,
    })
    data = _require_ok(response.json(), "获取 access_token")
    token = data.get("access_token") or ""
    if not token:
        raise WeChatApiError("获取 access_token 失败")
    return token


async def _upload_material(client: httpx.AsyncClient, token: str, filename: str, content: bytes) -> str:
    response = await client.post(
        MATERIAL_URL,
        params={"access_token": token, "type": "image"},
        files={"media": (filename, content, _media_type(filename))},
    )
    data = _require_ok(response.json(), "上传封面")
    media_id = data.get("media_id") or ""
    if not media_id:
        raise WeChatApiError("上传封面没有返回 media_id")
    return media_id


async def _upload_inline(client: httpx.AsyncClient, token: str, filename: str, content: bytes) -> str:
    response = await client.post(
        UPLOAD_IMG_URL,
        params={"access_token": token},
        files={"media": (filename, content, _media_type(filename))},
    )
    data = _require_ok(response.json(), "上传正文图片")
    url = data.get("url") or ""
    if not url:
        raise WeChatApiError("上传正文图片没有返回地址")
    return url


async def publish_article(
    client: httpx.AsyncClient,
    *,
    appid: str,
    secret: str,
    title: str,
    author: str,
    digest: str,
    content_html: str,
    cover_name: str,
    cover_bytes: bytes,
    body_images: list[tuple[str, bytes]],
) -> dict:
    token = await access_token(client, appid, secret)
    thumb_media_id = await _upload_material(client, token, cover_name, cover_bytes)
    html_parts = [content_html]
    for name, payload in body_images:
        url = await _upload_inline(client, token, name, payload)
        html_parts.append(f'<p><img src="{html.escape(url, quote=True)}"></p>')
    draft = await client.post(
        DRAFT_URL,
        params={"access_token": token},
        json={"articles": [{
            "title": title,
            "author": author,
            "digest": digest,
            "content": "".join(html_parts),
            "content_source_url": "",
            "thumb_media_id": thumb_media_id,
            "need_open_comment": 1,
            "only_fans_can_comment": 0,
        }]},
    )
    draft_data = _require_ok(draft.json(), "创建草稿")
    media_id = draft_data.get("media_id") or ""
    if not media_id:
        raise WeChatApiError("创建草稿没有返回 media_id")
    published = await client.post(
        PUBLISH_URL,
        params={"access_token": token},
        json={"media_id": media_id},
    )
    published_data = _require_ok(published.json(), "提交发表")
    return {
        "media_id": media_id,
        "publish_id": str(published_data.get("publish_id") or ""),
    }


async def article_summary(client: httpx.AsyncClient, appid: str, secret: str, day: str) -> list[dict]:
    token = await access_token(client, appid, secret)
    response = await client.post(
        SUMMARY_URL,
        params={"access_token": token},
        json={"begin_date": day, "end_date": day},
    )
    data = _require_ok(response.json(), "读取图文数据")
    items = data.get("list") or []
    if not isinstance(items, list):
        return []
    return [item for item in items if isinstance(item, dict)]
