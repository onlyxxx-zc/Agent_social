"""产品介绍的录入、查询和删除。"""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.dependencies.auth import get_current_user
from app.graph.assets import get_asset_library
from app.graph.knowledge import delete_source, get_document, list_documents, save_introduction
from app.graph.utils import get_store
from app.models.user import User

router = APIRouter(prefix="/knowledge", tags=["Knowledge"])


class KnowledgeItemRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    text: str = Field(..., min_length=1)
    product_name: str = Field(..., min_length=1, max_length=200)
    product_id: str = ""
    category: str = ""


class KnowledgeImage(BaseModel):
    asset_id: str
    url: str
    role: str = "product"
    product_id: str = ""


class KnowledgeItemSummary(BaseModel):
    source_id: str
    title: str
    product_id: str = ""
    product_name: str
    category: str = ""
    chunk_count: int
    created_at: str = ""
    cover_url: str = ""


class KnowledgeItemDetail(KnowledgeItemSummary):
    text: str = ""
    images: list[KnowledgeImage] = []


class KnowledgeListResponse(BaseModel):
    total: int
    items: list[KnowledgeItemSummary]


def _require_store(store):
    if store is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="知识库暂时不可用",
        )
    return store


@router.post("/items", response_model=KnowledgeItemSummary)
async def create_item(
    request: KnowledgeItemRequest,
    current_user: User = Depends(get_current_user),
) -> KnowledgeItemSummary:
    if len(request.text.strip()) < 20:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="产品介绍至少 20 个字符")
    store = _require_store(await get_store())
    source_id, chunk_count, product_id = await save_introduction(
        store,
        title=request.title,
        text=request.text,
        product_id=request.product_id,
        product_name=request.product_name,
        category=request.category,
    )
    return KnowledgeItemSummary(
        source_id=source_id,
        title=request.title.strip(),
        product_id=product_id,
        product_name=request.product_name.strip(),
        category=(request.category or "").strip(),
        chunk_count=chunk_count,
    )


@router.get("/items", response_model=KnowledgeListResponse)
async def get_items(
    q: str = "",
    category: str = "",
    product_id: str = "",
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
) -> KnowledgeListResponse:
    store = _require_store(await get_store())
    total, documents = await list_documents(
        store,
        q=q,
        category=category,
        product_id=product_id,
        limit=limit,
        offset=offset,
    )
    library = get_asset_library()
    items = []
    for doc in documents:
        images = await library.search_images(
            product_id=doc.get("product_id") or "",
            product_name=doc.get("product_name") or "",
            limit=1,
        )
        items.append(KnowledgeItemSummary(**doc, cover_url=images[0]["url"] if images else ""))
    return KnowledgeListResponse(total=total, items=items)


@router.get("/items/{source_id}", response_model=KnowledgeItemDetail)
async def get_item(
    source_id: str,
    current_user: User = Depends(get_current_user),
) -> KnowledgeItemDetail:
    store = _require_store(await get_store())
    document = await get_document(store, source_id)
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="没有这份产品介绍")
    images = await get_asset_library().search_images(
        product_id=document.get("product_id") or "",
        product_name=document.get("product_name") or "",
        limit=12,
    )
    return KnowledgeItemDetail(
        **document,
        cover_url=images[0]["url"] if images else "",
        images=[KnowledgeImage(**image) for image in images],
    )


@router.delete("/items/{source_id}")
async def remove_item(
    source_id: str,
    current_user: User = Depends(get_current_user),
) -> dict:
    store = _require_store(await get_store())
    deleted = await delete_source(store, source_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="没有这份产品介绍")
    return {"deleted": source_id}
