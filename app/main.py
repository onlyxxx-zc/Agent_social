"""
FastAPI 应用入口
AI 内容运营助手后端服务 (v1.1 - 添加日志系统)
"""
import asyncio
import sys
from pathlib import Path

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

# 确保 backend 目录在 Python 路径中
backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.core.config import settings
from app.core.db import init_db, close_db
from app.core.logger import setup_logging, app_logger
from app.core.middleware import RequestLoggingMiddleware
from app.graph.utils import setup_checkpointer, close_checkpointer, setup_store, close_store
from app.graph.workflow import get_graph
from app.services.metrics_schedule import start_metrics_schedule, stop_metrics_schedule
from app.services.publish_jobs import resume_wechat_checks, stop_wechat_checks
from app.services.thread_records import sync_existing_workflow_threads
from app.api.guanlan_page import router as guanlan_router
from app.api.v1.accounts import router as accounts_router
from app.api.v1.metrics import router as metrics_router
from app.api.v1.ops import router as ops_router
from app.api.v1.workflow import router as workflow_router
from app.api.v1.image import router as image_router
from app.api.v1.auth import router as auth_router
from app.api.v1.knowledge import router as knowledge_router
from app.api.v1.assets import router as assets_router
from app.api.v1.config import router as config_router
from app.graph.assets import ensure_product_asset_columns, import_fixture_catalog, load_asset_bytes
from app.services.knowledge_bootstrap import ensure_product_documents

# 初始化日志系统（在导入其他模块之前）
setup_logging(
    log_level=settings.log_level,
    log_target=settings.log_target,
    log_dir=settings.log_dir,
    json_logs=settings.log_json,
    console_output=settings.log_console,
    pii_anonymize=settings.log_pii_anonymize,
)


async def restore_product_knowledge(store) -> None:
    """知识库被清空时用随镜像发布的商品清单补回来，失败不影响主服务。"""
    try:
        saved = await ensure_product_documents(store)
        if saved:
            app_logger.info(f"Product knowledge restored: {saved} items")
    except Exception as exc:
        app_logger.error(f"Product knowledge restore failed: {exc}", error=str(exc))


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    应用生命周期管理

    启动时：
    - 初始化数据库连接
    - 初始化 LangGraph Checkpointer（创建必要的表）

    关闭时：
    - 关闭数据库连接
    - 关闭 Checkpointer 连接池
    """
    # 启动时执行
    app_logger.info(f"Starting {settings.app_name}...")

    # 上次进程被杀掉时，登录线程会跟着消失，但状态文件还停在“等待扫码”。
    # 不清掉的话页面会挂着一张没人接管的二维码，扫了必然没反应。
    try:
        from app.platforms.runtime import reset_pending_logins
        cleared = reset_pending_logins()
        if cleared:
            app_logger.info(f"Reset {cleared} pending platform logins")
    except Exception as exc:
        app_logger.warning(f"Reset pending logins failed: {exc}")
    
    try:
        # 初始化 SQLAlchemy 数据库
        app_logger.info("Initializing database connection...")
        await init_db()
        await ensure_product_asset_columns()
        imported = await import_fixture_catalog()
        stored = await load_asset_bytes()
        if imported or stored:
            app_logger.info(f"Product images: imported {imported}, stored {stored}")
        app_logger.db_connected(database_url=settings.database_url.split("@")[-1])  # 不记录密码
        
        # 初始化 LangGraph Checkpointer
        app_logger.info("Initializing LangGraph Checkpointer...")
        await setup_checkpointer()
        app_logger.info("Initializing product knowledge store...")
        store = await setup_store()
        asyncio.create_task(restore_product_knowledge(store))
        from app.services.runtime_config import apply_stored
        apply_stored()

        try:
            synced = await sync_existing_workflow_threads(await get_graph())
            app_logger.info(f"Synced {synced} workflow thread records")
        except Exception as exc:
            app_logger.error(f"Workflow thread sync failed: {exc}", error=str(exc))
        try:
            await resume_wechat_checks()
        except Exception as exc:
            app_logger.warning(f"微信发表核对恢复失败: {exc}")
        
        start_metrics_schedule()

        app_logger.service_started(
            app_name=settings.app_name,
            debug=settings.debug,
            log_level=settings.log_level,
            docs_url="http://localhost:8000/docs"
        )
        
        # 同时保留控制台输出，方便开发时查看
        print(f"[OK] {settings.app_name} started successfully!")
        print(f"[Docs] API docs: http://localhost:8000/docs")
        print(f"[Logs] Log files: {settings.log_dir}/")
        
    except Exception as e:
        app_logger.error(f"Startup failed: {str(e)}", error=str(e))
        raise
    
    yield
    
    # 关闭时执行
    app_logger.info(f"Stopping {settings.app_name}...")
    
    try:
        await stop_metrics_schedule()
        await stop_wechat_checks()
        await close_store()
        await close_checkpointer()
        await close_db()
        app_logger.db_disconnected()
        app_logger.service_stopped(app_name=settings.app_name)
    except Exception as e:
        app_logger.warning(f"Error during shutdown: {str(e)}", error=str(e))


# 创建 FastAPI 应用
app = FastAPI(
    title=settings.app_name,
    description="""
## AI 内容运营助手 API

为教育培训公司提供的自动化内容生成工作流服务。

### 核心功能

- **选题生成**: AI 根据主题方向生成多个候选选题
- **文章撰写**: AI 根据选定选题生成技术文章
- **人工审核**: 支持通过/驳回机制，驳回后可重写
- **配图生成**: 自动提取视觉要点并生成配图

### 工作流程

1. 启动工作流，AI 生成候选选题
2. 人工选择一个选题
3. AI 生成文章草稿
4. 人工审核（通过/驳回）
5. 通过后自动生成配图
6. 配图通过后发布到小红书、抖音或微信公众号，并回收平台数据
    """,
    version="1.0.0",
    lifespan=lifespan,
)

# 配置中间件（注意顺序：先添加的后执行）
# 1. 请求日志中间件
app.add_middleware(RequestLoggingMiddleware)

# 2. CORS 中间件
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 生产环境应限制具体域名
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
app.include_router(auth_router, prefix="/api/v1")
app.include_router(workflow_router, prefix="/api/v1")
app.include_router(image_router, prefix="/api/v1")
app.include_router(knowledge_router, prefix="/api/v1")
app.include_router(assets_router, prefix="/api/v1")
app.include_router(config_router, prefix="/api/v1")
app.include_router(metrics_router, prefix="/api/v1")
app.include_router(accounts_router, prefix="/api/v1")
app.include_router(ops_router, prefix="/api/v1")
app.include_router(guanlan_router)

# 挂载静态文件目录（用于访问生成的图片）
static_dir = Path(__file__).parent.parent / "static"
static_dir.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


@app.get("/")
async def root():
    """根路径 - 服务健康检查"""
    return {
        "service": settings.app_name,
        "status": "running",
        "version": "1.0.0",
        "docs": "/docs"
    }


@app.get("/health")
async def health_check():
    """健康检查接口"""
    return {
        "status": "healthy",
        "service": settings.app_name
    }


if __name__ == "__main__":
    import os
    import uvicorn

    os.chdir(backend_dir)
    os.environ["PYTHONPATH"] = (
        str(backend_dir) + os.pathsep + os.environ.get("PYTHONPATH", "")
    )
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.debug,
        app_dir=str(backend_dir),
    )
