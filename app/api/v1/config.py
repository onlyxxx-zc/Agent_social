"""前端配置页。只暴露模型和发布需要改的项，不暴露数据库和登录密钥。"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.dependencies.auth import get_current_user
from app.models.user import User
from app.services.connectivity import probe_configured
from app.services.runtime_config import public_fields, save_values

router = APIRouter(prefix="/config", tags=["Config"])


class ConfigUpdate(BaseModel):
    values: dict[str, str] = Field(default_factory=dict)


@router.get("")
async def read_config(current_user: User = Depends(get_current_user)) -> dict:
    del current_user
    return {"groups": public_fields()}


@router.post("/test")
async def test_config(
    target: str = "",
    current_user: User = Depends(get_current_user),
) -> dict:
    """target 为空测全部，传 key（chat / chat_fast / embedding / image / wechat）只测一项。"""
    del current_user
    try:
        return {"checks": await probe_configured(target)}
    except KeyError:
        raise HTTPException(status_code=400, detail="没有这个测试项")


@router.put("")
async def update_config(body: ConfigUpdate, current_user: User = Depends(get_current_user)) -> dict:
    del current_user
    return {"groups": save_values(body.values)}
