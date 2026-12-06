"""用各厂商通用的 OpenAI 风格接口做一次最小请求，确认密钥和地址能通。"""
import asyncio
import os

import httpx

from app.core.config import settings
from app.services.image_service import image_service


def join_url(base: str, suffix: str) -> str:
    root = (base or "").strip().rstrip("/")
    if not root:
        return ""
    if root.endswith(suffix):
        return root
    return root + suffix


def _result(name: str, ok: bool | None, detail: str) -> dict:
    return {"name": name, "ok": ok, "detail": detail[:180]}


def _skipped(name: str) -> dict:
    return _result(name, None, "未填写")


def _error_text(response: httpx.Response) -> str:
    text = response.text.replace("\n", " ").strip()
    return f"HTTP {response.status_code} {text}"[:180]


async def _post_json(url: str, key: str, payload: dict) -> httpx.Response:
    async with httpx.AsyncClient(timeout=40) as client:
        return await client.post(
            url,
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json=payload,
        )


async def probe_chat(name: str, base: str, key: str, model: str) -> dict:
    if not key.strip() or not model.strip():
        return _skipped(name)
    url = join_url(base, "/chat/completions")
    payloads = (
        {
            "model": model,
            "messages": [{"role": "user", "content": "回复一个字：好"}],
            "max_tokens": 8,
        },
        {
            "model": model,
            "messages": [{"role": "user", "content": "回复一个字：好"}],
            "max_completion_tokens": 8,
        },
    )
    response = None
    try:
        for index, payload in enumerate(payloads):
            response = await _post_json(url, key, payload)
            if response.status_code < 400 or index == len(payloads) - 1:
                break
            if response.status_code != 400:
                break
    except Exception as exc:
        return _result(name, False, str(exc))
    if response is None or response.status_code >= 400:
        return _result(name, False, _error_text(response) if response is not None else "没有响应")
    return _result(name, True, f"{model} 可以对话")


async def probe_embedding(name: str, base: str, key: str, model: str) -> dict:
    if not model.strip():
        return _skipped(name)
    token = key.strip() or os.getenv("LLM_API_KEY", "")
    if not token:
        return _skipped(name)
    root = base or os.getenv("LLM_BASE_URL", "")
    preferred = "vision" in model or "multimodal" in model
    last = None
    try:
        for multimodal in (preferred, not preferred):
            suffix = "/embeddings/multimodal" if multimodal else "/embeddings"
            payload = (
                {"model": model, "input": [{"type": "text", "text": "ping"}]}
                if multimodal
                else {"model": model, "input": "ping"}
            )
            last = await _post_json(join_url(root, suffix), token, payload)
            if last.status_code < 400:
                detail = f"{model} 可以返回向量"
                if multimodal != preferred:
                    detail = "多模态向量接口可用" if multimodal else "普通 /embeddings 可用"
                    detail += "。模型名含 vision 或 multimodal 时才走多模态接口"
                return _result(name, True, detail)
    except Exception as exc:
        return _result(name, False, str(exc))
    return _result(name, False, _error_text(last) if last is not None else "没有响应")


async def probe_image(name: str) -> dict:
    if not image_service.api_key or not image_service.model:
        return _skipped(name)
    try:
        response = await image_service._post_generation("一个白色方块")
    except Exception as exc:
        return _result(name, False, str(exc))
    if response.status_code >= 400:
        return _result(name, False, _error_text(response))
    return _result(name, True, f"{image_service.model} 可以出图")


async def probe_wechat(name: str) -> dict:
    appid = (settings.wechat_app_id or "").strip()
    secret = (settings.wechat_app_secret or "").strip()
    if not appid or not secret:
        return _skipped(name)
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.get(
                "https://api.weixin.qq.com/cgi-bin/token",
                params={"grant_type": "client_credential", "appid": appid, "secret": secret},
            )
        data = response.json()
    except Exception as exc:
        return _result(name, False, str(exc))
    if data.get("access_token"):
        return _result(name, True, "公众号凭证可用")
    return _result(name, False, str(data.get("errmsg") or "没有拿到凭证")[:180])


def _targets() -> list[dict]:
    """每个测试项是一个独立目标，页面上可以只点某一项。"""
    key = os.getenv("LLM_API_KEY", "")
    base = os.getenv("LLM_BASE_URL", "")
    fast = os.getenv("LLM_MODEL_FAST", "")
    main = os.getenv("LLM_MODEL", "")
    embedding_base = os.getenv("EMBEDDING_BASE_URL", "") or base
    targets = [
        {
            "key": "chat",
            "name": "写作模型",
            "run": lambda: probe_chat("写作模型", base, key, main),
        },
        {
            "key": "chat_fast",
            "name": "快速模型",
            "run": lambda: probe_chat("快速模型", base, key, fast),
        },
        {
            "key": "embedding",
            "name": "向量模型",
            "run": lambda: probe_embedding(
                "向量模型",
                embedding_base,
                os.getenv("EMBEDDING_API_KEY", ""),
                os.getenv("EMBEDDING_MODEL", ""),
            ),
        },
        {
            "key": "image",
            "name": "配图模型",
            "run": lambda: probe_image("配图模型"),
        },
        {
            "key": "wechat",
            "name": "公众号",
            "run": lambda: probe_wechat("公众号"),
        },
    ]
    return targets


async def probe_configured(target: str = "") -> list[dict]:
    """target 为空时测全部；传具体 key 时只测这一项。"""
    targets = _targets()
    wanted = (target or "").strip()
    if wanted:
        targets = [item for item in targets if item["key"] == wanted]
        if not targets:
            raise KeyError(wanted)
    results = await asyncio.gather(*(item["run"]() for item in targets))
    return [{**result, "key": item["key"]} for item, result in zip(targets, results)]
