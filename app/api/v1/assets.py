"""商品图的读取、上传与删除。二进制存在 product_assets.content 里。"""
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from app.core.db import async_session_factory
from app.dependencies.auth import get_current_user
from app.graph.assets import get_asset_library
from app.models.product_asset import ProductAsset
from app.models.user import User

router = APIRouter(prefix="/assets", tags=["Assets"])

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
ALLOWED_MIME = {"image/jpeg", "image/png", "image/webp", "image/gif"}
ROLE_VALUES = {"cover", "product", "detail", "scene"}
_SUFFIX_MIME = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".gif": "image/gif"}


class AssetItem(BaseModel):
    asset_id: str
    url: str
    role: str = "product"
    product_id: str = ""


class AssetListResponse(BaseModel):
    total: int
    items: list[AssetItem]


@router.get("", response_model=AssetListResponse)
async def list_assets(
    product_id: str = "",
    product_name: str = "",
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
) -> AssetListResponse:
    images = await get_asset_library().search_images(
        product_id=product_id,
        product_name=product_name,
        limit=limit,
    )
    return AssetListResponse(total=len(images), items=[AssetItem(**image) for image in images])


@router.post("/upload", response_model=AssetItem)
async def upload_asset(
    file: UploadFile = File(...),
    product_id: str = Form(""),
    product_name: str = Form(""),
    role: str = Form("product"),
    current_user: User = Depends(get_current_user),
) -> AssetItem:
    content = await file.read()
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="图片内容为空")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="图片不能超过 10MB")
    mime = (file.content_type or "").split(";")[0].strip().lower()
    if mime not in ALLOWED_MIME:
        suffix = Path(file.filename or "").suffix.lower()
        mime = _SUFFIX_MIME.get(suffix, "")
    if mime not in ALLOWED_MIME:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="只支持 JPG、PNG、WEBP、GIF 图片")
    role = role if role in ROLE_VALUES else "product"

    asset_id = uuid.uuid4().hex
    row = ProductAsset(
        asset_id=asset_id,
        product_id=(product_id or "").strip(),
        product_name=(product_name or "").strip(),
        role=role,
        url=f"/api/v1/assets/{asset_id}/file",
        file_path="",
        content=content,
        mime=mime,
    )
    async with async_session_factory() as session:
        session.add(row)
        await session.commit()
    return AssetItem(
        asset_id=asset_id,
        url=row.url,
        role=role,
        product_id=row.product_id or "",
    )


@router.delete("/{asset_id}")
async def delete_asset(
    asset_id: str,
    current_user: User = Depends(get_current_user),
) -> dict:
    async with async_session_factory() as session:
        row = await session.get(ProductAsset, asset_id)
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="没有这张商品图")
        await session.delete(row)
        await session.commit()
    return {"deleted": asset_id}


@router.get("/{asset_id}/file")
async def asset_file(asset_id: str):
    async with async_session_factory() as session:
        row = await session.get(ProductAsset, asset_id)
    if row is not None and row.content:
        return Response(
            content=bytes(row.content),
            media_type=row.mime or "image/jpeg",
            headers={"Cache-Control": "public, max-age=86400"},
        )
    path = Path(row.file_path) if row is not None and (row.file_path or "").strip() else None
    if path is not None and path.is_file():
        return FileResponse(path)
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="没有这张商品图")
