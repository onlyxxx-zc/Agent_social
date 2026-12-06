"""
数据库连接模块
配置 SQLAlchemy AsyncSession
"""
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncSession, 
    AsyncEngine,
    AsyncConnection,
    create_async_engine,
    async_sessionmaker
)
from sqlalchemy.orm import declarative_base
from app.core.config import settings

# 创建异步引擎
engine = create_async_engine(
    settings.async_database_url,
    echo=settings.debug,
    hide_parameters=True,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
)

# 创建异步会话工厂
async_session_factory = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)

# 声明基类
Base = declarative_base()


async def migrate_workflow_thread_columns(conn: AsyncConnection) -> None:
    """保留已有索引数据，并解除旧表的编号、产品名和选题长度限制。"""
    # create_all() 不会升级已有表。只修改仍带长度限制的列，避免每次启动锁表。
    await conn.exec_driver_sql("""
        DO $$
        DECLARE
            alterations text;
        BEGIN
            SELECT string_agg(format('ALTER COLUMN %I TYPE text', attname), ', ')
              INTO alterations
              FROM pg_attribute
             WHERE attrelid = 'workflow_threads'::regclass
               AND attname IN ('thread_id', 'product_name', 'selected_topic')
               AND atttypid = 'varchar'::regtype AND atttypmod > 0;
            IF alterations IS NOT NULL THEN
                EXECUTE 'ALTER TABLE workflow_threads ' || alterations;
            END IF;
        END
        $$;
    """)


async def get_async_session() -> AsyncGenerator[AsyncSession, None]:
    """
    获取异步数据库会话
    用于 FastAPI 依赖注入
    """
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db() -> None:
    """
    初始化数据库（创建表）
    """
    from app.models.content_metric import ContentMetric  # noqa: F401
    from app.models.product_asset import ProductAsset  # noqa: F401
    from app.models.user import User  # noqa: F401
    from app.models.workflow_thread import WorkflowThread  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await migrate_workflow_thread_columns(conn)
    print("[DB] Database initialized")


async def close_db() -> None:
    """
    关闭数据库连接
    """
    await engine.dispose()
    print("[DB] Database connection closed")
