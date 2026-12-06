"""导入并查看写回内容记录的平台数据。"""
from fastapi import APIRouter, Depends, HTTPException, status

from app.core.logger import app_logger
from app.core.db import async_session_factory
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.services.platform_metrics import import_platform_metrics, metrics_for_thread

router = APIRouter(prefix="/metrics", tags=["Metrics"])


def _own_thread(thread_id: str, user: User) -> None:
    if not thread_id.startswith(str(user.id)):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权查看这条内容的数据")


@router.post("/import")
async def import_metrics(current_user: User = Depends(get_current_user)) -> dict:
    """从本机 data/platform_metrics 导入，并在已配置时拉取公众号昨日图文数据。"""
    del current_user
    try:
        result = await import_platform_metrics()
    except Exception as exc:
        app_logger.error(f"平台数据导入失败: {exc}", error=str(exc))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"导入平台数据失败: {exc}")
    return result


@router.get("/{thread_id}")
async def get_thread_metrics(thread_id: str, current_user: User = Depends(get_current_user)) -> dict:
    _own_thread(thread_id, current_user)
    async with async_session_factory() as session:
        return await metrics_for_thread(session, thread_id)
