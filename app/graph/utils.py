"""
LangGraph 工具函数模块
包含 Checkpointer 初始化等工具函数

LangGraph 1.0+ 语法

使用 PostgreSQL 模式：使用 AsyncPostgresSaver，数据持久化到数据库
"""
import os
from contextlib import AsyncExitStack
import psycopg
from typing import Union

from langgraph.checkpoint.base import BaseCheckpointSaver
from psycopg_pool import AsyncConnectionPool
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from app.core.config import settings

# 全局 Checkpointer 实例
_checkpointer: Union[AsyncPostgresSaver, None] = None
# 全局连接池实例
_connection_pool: AsyncConnectionPool | None = None
_store = None
_store_stack: AsyncExitStack | None = None
_store_ready = False
_store_failed = False


async def setup_checkpointer() -> BaseCheckpointSaver:
    """
    设置并初始化 Checkpointer
    
    使用 AsyncPostgresSaver (PostgreSQL 持久化)
    
    Returns:
        配置好的 Checkpointer 实例
    """
    global _checkpointer, _connection_pool
    
    if _checkpointer is not None:
        return _checkpointer
    
    # 使用 PostgreSQL Checkpointer (数据持久化)
    print(f"[Checkpointer] Connecting to PostgreSQL: {settings.postgres_uri.split('@')[-1]}")
    
    # 首先使用 autocommit 模式的连接来执行 setup()
    # 因为 CREATE INDEX CONCURRENTLY 不能在事务块中运行
    async with await psycopg.AsyncConnection.connect(
        settings.postgres_uri,
        autocommit=True
    ) as setup_conn:
        # 创建临时 checkpointer 用于 setup
        temp_checkpointer = AsyncPostgresSaver(setup_conn)
        await temp_checkpointer.setup()
        print("[OK] Checkpointer tables created/verified")
    
    # 创建异步连接池用于正常操作
    _connection_pool = AsyncConnectionPool(
        conninfo=settings.postgres_uri,
        min_size=1,
        max_size=10,
        open=False,  # 稍后手动打开
    )
    
    # 打开连接池
    await _connection_pool.open()
    
    # 创建 PostgreSQL Checkpointer
    _checkpointer = AsyncPostgresSaver(_connection_pool)
    
    print("[OK] PostgreSQL Checkpointer initialized - data will persist")
    
    return _checkpointer


async def get_checkpointer() -> BaseCheckpointSaver:
    """
    获取已初始化的 Checkpointer 实例
    
    Returns:
        Checkpointer 实例 (AsyncPostgresSaver)
        
    Raises:
        RuntimeError: 如果 Checkpointer 未初始化
    """
    global _checkpointer
    
    if _checkpointer is None:
        return await setup_checkpointer()
    
    return _checkpointer


async def setup_store():
    """打开产品介绍 Store。向量扩展不可用时退回精确匹配，不阻断主服务。"""
    global _store, _store_stack, _store_ready, _store_failed

    if _store_ready or _store_failed:
        return _store

    from langgraph.store.postgres.aio import AsyncPostgresStore

    index = _embedding_index()
    try:
        _store_stack, _store = await _open_store(AsyncPostgresStore, index)
        await _store.setup()
    except Exception as exc:
        if index is None:
            _store_failed = True
            _store = None
            print(f"[Store] 知识库未启用: {exc}")
            await _close_store_stack()
            return _store
        print(f"[Store] 向量索引未启用，改为精确匹配: {exc}")
        await _close_store_stack()
        try:
            _store_stack, _store = await _open_store(AsyncPostgresStore, None)
            await _store.setup()
        except Exception as fallback_exc:
            _store_failed = True
            _store = None
            print(f"[Store] 知识库未启用: {fallback_exc}")
            await _close_store_stack()
            return _store
    _store_ready = True
    print("[OK] Product knowledge store ready")
    return _store


def _embedding_index():
    embed_model = (settings.embedding_model or os.getenv("EMBEDDING_MODEL") or "").strip()
    if not embed_model or settings.embedding_dims <= 0:
        return None
    api_key = (
        settings.embedding_api_key
        or os.getenv("EMBEDDING_API_KEY")
        or os.getenv("LLM_API_KEY")
        or ""
    ).strip()
    base_url = (
        settings.embedding_base_url
        or os.getenv("EMBEDDING_BASE_URL")
        or os.getenv("LLM_BASE_URL")
        or "https://ark.cn-beijing.volces.com/api/v3"
    ).strip()
    if "vision" in embed_model or "multimodal" in embed_model:
        from app.services.ark_embeddings import ArkMultimodalEmbeddings
        embeddings = ArkMultimodalEmbeddings(embed_model, api_key, base_url)
    else:
        from langchain_openai import OpenAIEmbeddings
        embeddings = OpenAIEmbeddings(
            model=embed_model,
            base_url=base_url,
            api_key=api_key,
            check_embedding_ctx_length=False,
        )
    return {
        "dims": settings.embedding_dims,
        "embed": embeddings,
        "fields": ["search_text"],
        "ann_index_config": {
            "kind": "hnsw",
            "vector_type": "halfvec",
        },
    }


async def _open_store(store_cls, index):
    stack = AsyncExitStack()
    kwargs = {"index": index} if index else {}
    store = await stack.enter_async_context(
        store_cls.from_conn_string(settings.postgres_uri, **kwargs)
    )
    return stack, store


async def _close_store_stack():
    global _store_stack
    if _store_stack is not None:
        await _store_stack.aclose()
        _store_stack = None


async def get_store():
    if _store_ready or _store_failed:
        return _store
    return await setup_store()


async def close_store() -> None:
    global _store, _store_stack, _store_ready, _store_failed
    if _store_stack is not None:
        await _store_stack.aclose()
    _store = None
    _store_stack = None
    _store_ready = False
    _store_failed = False


async def close_checkpointer() -> None:
    """
    关闭 Checkpointer 和连接池
    
    需要关闭连接池释放资源
    """
    global _checkpointer, _connection_pool
    
    if _connection_pool is not None:
        # 关闭 PostgreSQL 连接池
        await _connection_pool.close()
        _connection_pool = None
        print("[Checkpointer] PostgreSQL connection pool closed")
    
    _checkpointer = None
    print("[Checkpointer] Cleaned up")
