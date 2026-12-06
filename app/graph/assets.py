"""素材库读取。商品图的二进制存在 PostgreSQL 的 product_assets 里。"""
import json
from pathlib import Path
from typing import Literal, Protocol, TypedDict

from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import async_session_factory
from app.models.product_asset import ProductAsset

STATIC_ROOT = Path(__file__).resolve().parents[2] / "static"
CATALOG_PATH = STATIC_ROOT / "images" / "fixtures" / "catalog.json"
_ASSET_FILE_PREFIX = "/api/v1/assets/"
_ASSET_FILE_SUFFIX = "/file"
_sync_engine = None
_MIME = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".bmp": "image/bmp",
}


class AssetImage(TypedDict):
    asset_id: str
    url: str
    role: Literal["cover", "product", "detail", "scene"]
    product_id: str


class AssetLibrary(Protocol):
    async def search_images(
        self, *, product_id: str, product_name: str, limit: int = 6
    ) -> list[AssetImage]: ...


def asset_public_url(
    asset_id: str,
    file_path: str = "",
    stored_url: str = "",
    static_root: Path = STATIC_ROOT,
    has_content: bool = False,
) -> str:
    """库里有图片内容时走素材接口。否则沿用静态文件或原来的地址。"""
    if has_content and (asset_id or "").strip():
        return f"{_ASSET_FILE_PREFIX}{asset_id.strip()}{_ASSET_FILE_SUFFIX}"
    path = Path(file_path) if (file_path or "").strip() else None
    if path is not None:
        try:
            relative = path.resolve().relative_to(static_root.resolve())
        except (OSError, ValueError):
            relative = None
        if relative is not None and ".." not in relative.parts:
            return "/static/" + relative.as_posix()
    stored = (stored_url or "").strip()
    if stored.startswith("/static/") or stored.startswith("http://") or stored.startswith("https://"):
        return stored
    if (asset_id or "").strip():
        return f"{_ASSET_FILE_PREFIX}{asset_id.strip()}{_ASSET_FILE_SUFFIX}"
    return stored


def asset_id_from_url(reference: str) -> str:
    reference = (reference or "").strip()
    if not reference.startswith(_ASSET_FILE_PREFIX) or not reference.endswith(_ASSET_FILE_SUFFIX):
        return ""
    asset_id = reference[len(_ASSET_FILE_PREFIX):-len(_ASSET_FILE_SUFFIX)].strip("/")
    if not asset_id or "/" in asset_id or "\\" in asset_id:
        return ""
    return asset_id


def asset_bytes_for_url(reference: str) -> tuple[bytes, str] | None:
    """配图时从数据库取出图片内容。"""
    asset_id = asset_id_from_url(reference)
    if not asset_id:
        return None
    with Session(_sync_asset_engine()) as session:
        row = session.execute(
            select(ProductAsset.content, ProductAsset.mime).where(ProductAsset.asset_id == asset_id)
        ).one_or_none()
    if row is None or not row.content:
        return None
    return bytes(row.content), row.mime or "image/jpeg"


def asset_file_for_url(reference: str) -> Path | None:
    """内容还没入库时，退回磁盘上的文件。"""
    asset_id = asset_id_from_url(reference)
    if not asset_id:
        return None
    with Session(_sync_asset_engine()) as session:
        row = session.get(ProductAsset, asset_id)
    if row is None or not (row.file_path or "").strip():
        return None
    path = Path(row.file_path)
    return path if path.is_file() else None


class PostgresAssetLibrary:
    async def search_images(
        self, *, product_id: str, product_name: str, limit: int = 6
    ) -> list[AssetImage]:
        product_id = (product_id or "").strip()
        product_name = (product_name or "").strip()
        if not product_id and not product_name:
            return []
        conditions = []
        if product_id:
            conditions.append(ProductAsset.product_id == product_id)
        if product_name:
            conditions.append(ProductAsset.product_name == product_name)
        stored = func.coalesce(func.octet_length(ProductAsset.content), 0)
        statement = (
            select(
                ProductAsset.asset_id,
                ProductAsset.product_id,
                ProductAsset.role,
                ProductAsset.url,
                ProductAsset.file_path,
                (stored > 0).label("has_content"),
            )
            .where(or_(*conditions))
            .order_by(ProductAsset.created_at, ProductAsset.asset_id)
            .limit(limit)
        )
        async with async_session_factory() as session:
            rows = (await session.execute(statement)).all()
        return [
            {
                "asset_id": row.asset_id,
                "url": asset_public_url(
                    row.asset_id,
                    row.file_path or "",
                    row.url or "",
                    has_content=bool(row.has_content),
                ),
                "role": row.role or "product",
                "product_id": row.product_id or "",
            }
            for row in rows
        ]


def get_asset_library() -> AssetLibrary:
    return PostgresAssetLibrary()


async def ensure_product_asset_columns() -> None:
    """已有的表补上图片内容字段。create_all 不会改旧表。"""
    from app.core.db import engine

    statements = (
        "ALTER TABLE product_assets ADD COLUMN IF NOT EXISTS content BYTEA",
        "ALTER TABLE product_assets ADD COLUMN IF NOT EXISTS mime VARCHAR(64) NOT NULL DEFAULT ''",
    )
    async with engine.begin() as conn:
        for statement in statements:
            await conn.execute(text(statement))


async def load_asset_bytes() -> int:
    """把还留在磁盘上的商品图读进 content。已经入库的不覆盖。"""
    updated = 0
    async with async_session_factory() as session:
        rows = (await session.execute(
            select(ProductAsset).where(func.coalesce(func.octet_length(ProductAsset.content), 0) == 0)
        )).scalars().all()
        for row in rows:
            loaded = _bytes_from_record(row.file_path or "", row.url or "")
            if loaded is None:
                continue
            row.content, row.mime = loaded
            updated += 1
        await session.commit()
    return updated


async def import_fixture_catalog() -> int:
    """把原来的 catalog.json 补进素材表。已有的 asset_id 不覆盖。"""
    if not CATALOG_PATH.is_file():
        return 0
    records = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    added = 0
    async with async_session_factory() as session:
        for record in records:
            asset_id = (record.get("asset_id") or "").strip()
            if not asset_id or await session.get(ProductAsset, asset_id):
                continue
            url = (record.get("url") or "").strip()
            file_path = (record.get("file_path") or "").strip()
            if not file_path and url.startswith("/static/"):
                file_path = str((STATIC_ROOT / url[len("/static/"):]).resolve())
            content, mime = _bytes_from_record(file_path, url) or (None, "")
            session.add(ProductAsset(
                asset_id=asset_id,
                product_id=(record.get("product_id") or "").strip(),
                product_name=(record.get("product_name") or "").strip(),
                role=(record.get("role") or "product").strip() or "product",
                url=url,
                file_path=file_path,
                content=content,
                mime=mime,
            ))
            await session.commit()
            added += 1
    return added


def upsert_assets_sync(records: list[dict]) -> None:
    """给种子脚本用。按 asset_id 写入或更新。"""
    engine = _sync_asset_engine()
    ProductAsset.__table__.create(engine, checkfirst=True)
    with Session(engine) as session:
        for record in records:
            asset_id = (record.get("asset_id") or "").strip()
            if not asset_id:
                continue
            row = session.get(ProductAsset, asset_id)
            file_path = (record.get("file_path") or "").strip()
            url = (record.get("url") or "").strip()
            loaded = _bytes_from_record(file_path, url)
            values = {
                "product_id": (record.get("product_id") or "").strip(),
                "product_name": (record.get("product_name") or "").strip(),
                "role": (record.get("role") or "product").strip() or "product",
                "url": url,
                "file_path": file_path,
            }
            if loaded is not None:
                values["content"], values["mime"] = loaded
            if row is None:
                session.add(ProductAsset(asset_id=asset_id, **values))
            else:
                for key, value in values.items():
                    setattr(row, key, value)
        session.commit()


def _bytes_from_record(file_path: str, url: str) -> tuple[bytes, str] | None:
    path = Path(file_path) if (file_path or "").strip() else None
    if path is None or not path.is_file():
        if (url or "").startswith("/static/"):
            path = STATIC_ROOT / url[len("/static/"):]
    if path is None or not path.is_file():
        return None
    return path.read_bytes(), _MIME.get(path.suffix.lower(), "application/octet-stream")


def _sync_asset_engine():
    global _sync_engine
    if _sync_engine is None:
        from sqlalchemy import create_engine
        _sync_engine = create_engine(settings.postgres_uri, pool_pre_ping=True)
    return _sync_engine
