"""运营取产品介绍时，可选地改读共享知识。没配置就继续用原来的 Store。"""
import logging
import os

import httpx

log = logging.getLogger(__name__)


async def platform_introduction(product_id: str) -> list[dict] | None:
    base = os.getenv("SHOP_PLATFORM_URL", "").strip().rstrip("/")
    mode = os.getenv("SHOP_READ_MODE", "").strip()
    product_id = (product_id or "").strip()
    if not base or mode not in {"dual", "shared"} or not product_id:
        return None
    headers = {
        "Authorization": f"Bearer {os.getenv('SHOP_SERVICE_TOKEN', '')}",
        "X-Shop-Caller": "studio",
    }
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            response = await client.get(
                f"{base}/api/desk/knowledge/intro",
                params={"sku": product_id},
                headers=headers,
            )
            response.raise_for_status()
            item = response.json().get("item")
    except Exception as exc:
        log.warning("共享产品介绍读不到: %s", type(exc).__name__)
        if mode == "shared":
            return []
        return None
    if not item:
        return [] if mode == "shared" else None
    return [{
        "text": item.get("body") or "",
        "product_id": product_id,
        "product_name": item.get("fact_label") or "",
        "title": item.get("fact_label") or "",
        "category": item.get("category") or "",
    }]
