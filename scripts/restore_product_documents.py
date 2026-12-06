"""把随镜像发布的商品清单补进知识库。

默认只在 Store 里一条产品资料都没有时补种；加 --force 会重新写入全部商品
（同 product_id 的旧记录会被替换）。
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.graph.utils import close_store, setup_store
from app.services.knowledge_bootstrap import ensure_product_documents


async def main(force: bool) -> None:
    store = await setup_store()
    if store is None:
        print("知识库不可用，先检查数据库连接与向量配置")
        return
    saved = await ensure_product_documents(store, force=force)
    print(f"补种 {saved} 件产品资料")
    await close_store()


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main("--force" in sys.argv))
