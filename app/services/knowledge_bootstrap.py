"""产品资料自愈。

商品图存在 product_assets 里，产品文案存在 LangGraph Store 里。数据库一旦重建，
图片能靠 catalog.json 自动补回来，文案却没有兜底，产品资料页就会变成 0 件。
这里把随镜像发布的商品清单当成兜底：Store 里一条资料都没有时自动补种。
只在空库时动手，已有资料不会被覆盖。
"""
import json
from pathlib import Path

from app.graph.knowledge import NAMESPACE, save_introduction

PLATFORM = "xiaohongshu"
CATALOG_PATH = Path(__file__).resolve().parents[1] / "graph" / "demo_products.json"


def load_catalog() -> list[dict]:
    if not CATALOG_PATH.is_file():
        return []
    try:
        data = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [
        item for item in data
        if isinstance(item, dict) and (item.get("product_name") or "").strip() and (item.get("text") or "").strip()
    ]


async def ensure_product_documents(store, *, force: bool = False) -> int:
    """知识库为空时按清单补种。返回补种条数。"""
    if store is None:
        return 0
    catalog = load_catalog()
    if not catalog:
        return 0
    if not force and await _has_documents(store):
        return 0
    saved = 0
    for product in catalog:
        try:
            await save_introduction(
                store,
                title=(product.get("title") or product["product_name"]).strip(),
                text=product["text"],
                product_id=(product.get("product_id") or "").strip(),
                product_name=product["product_name"].strip(),
                category=(product.get("category") or "").strip(),
            )
        except Exception as exc:  # 单件失败不影响其它商品
            print(f"[Knowledge] 补种失败 {product.get('product_id')}: {exc}")
            continue
        saved += 1
    return saved


async def _has_documents(store) -> bool:
    items = await store.asearch(NAMESPACE, filter={"platform": PLATFORM}, limit=1)
    return bool(items)
