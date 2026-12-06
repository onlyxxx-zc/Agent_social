"""产品介绍的切段、挑选和 Store 读写。"""
import uuid
from datetime import datetime, timezone

NAMESPACE = ("kb", "xiaohongshu")
PROMPT_LIMIT = 4000
CHUNK_SIZE = 800
CHUNK_OVERLAP = 80
PAGE_SIZE = 200

DUPLICATE_NAME_WARNING = "有多份同名产品介绍，请从列表里选择一份"
MISS_WARNING = "没有命中产品介绍"
TRUNCATE_WARNING = "产品介绍超过 4000 字，文末没有进入这次生成"
STORE_UNAVAILABLE = "知识库暂时不可用"


def chunk_introduction(text: str) -> list[str]:
    """按空行拆段，超长段重叠切开，再把短段合并到 800 字以内。"""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized:
        return []
    paragraphs = [part.strip() for part in _split_blank_lines(normalized) if part.strip()]
    pieces: list[str] = []
    for paragraph in paragraphs:
        pieces.extend(_hard_split(paragraph))
    return _merge_short(pieces)


def build_search_text(category: str, product_name: str, chunk_text: str) -> str:
    category = (category or "").strip()
    product_name = (product_name or "").strip()
    if category:
        return f"品类：{category}\n产品名：{product_name}\n{chunk_text}"
    return f"产品名：{product_name}\n{chunk_text}"


def assign_product_id(requested: str, existing: list[dict] | None) -> str:
    """没填编号时，同名只有一个编号就沿用，否则新生成一个。"""
    requested = (requested or "").strip()
    if requested:
        return requested
    found: list[str] = []
    for row in existing or []:
        product_id = (row.get("product_id") or "").strip()
        if product_id and product_id not in found:
            found.append(product_id)
    if len(found) == 1:
        return found[0]
    return uuid.uuid4().hex


def choose_introduction(
    items: list[dict],
    *,
    source_id: str = "",
    product_id: str = "",
    product_name: str = "",
) -> tuple[list[dict], str]:
    """从已经取回的记录里选定一份介绍。不使用语义分数挑产品。"""
    source_id = (source_id or "").strip()
    product_id = (product_id or "").strip()
    product_name = (product_name or "").strip()
    items = items or []

    if source_id:
        matched = [item for item in items if item.get("source_id") == source_id]
        if matched:
            return _sorted_chunks(matched), ""

    if product_id:
        matched = [item for item in items if (item.get("product_id") or "") == product_id]
        if matched:
            latest = _latest_source_id(matched)
            chosen = [item for item in matched if item.get("source_id") == latest]
            return _sorted_chunks(chosen), ""

    if product_name:
        matched = [
            item for item in items
            if (item.get("product_name") or "").strip() == product_name
        ]
        source_ids = {item.get("source_id") for item in matched}
        if len(source_ids) > 1:
            return [], DUPLICATE_NAME_WARNING
        if len(source_ids) == 1:
            return _sorted_chunks(matched), ""

    return [], MISS_WARNING


def render_introduction(chunks: list[dict]) -> tuple[str, list[str]]:
    text = "\n\n".join((chunk.get("text") or "") for chunk in chunks if chunk.get("text"))
    if len(text) <= PROMPT_LIMIT:
        return text, []
    return text[:PROMPT_LIMIT], [TRUNCATE_WARNING]


def merge_warning_lists(current: list[str] | None, extra: list[str] | None) -> list[str]:
    merged = list(current or [])
    for item in extra or []:
        if item and item not in merged:
            merged.append(item)
    return merged


def public_hits(hits: list[dict] | None) -> list[dict]:
    result = []
    for hit in hits or []:
        result.append({
            "title": hit.get("title") or "",
            "product_id": hit.get("product_id") or "",
            "category": hit.get("category") or "",
        })
    return result


def introduction_fields(hits: list[dict] | None) -> tuple[str, str]:
    text, _warnings = render_introduction(hits or [])
    category = ""
    for hit in hits or []:
        if (hit.get("category") or "").strip():
            category = hit["category"].strip()
            break
    return text, category


async def resolve_product_context(
    store,
    *,
    source_id: str = "",
    product_id: str = "",
    product_name: str = "",
) -> tuple[list[dict], list[str]]:
    if store is None:
        return [], [STORE_UNAVAILABLE]

    source_id = (source_id or "").strip()
    product_id = (product_id or "").strip()
    product_name = (product_name or "").strip()
    try:
        rows: list[dict] = []
        if source_id:
            rows = await _fetch(store, {"platform": "xiaohongshu", "source_id": source_id})
        if not rows and product_id:
            rows = await _fetch(store, {"platform": "xiaohongshu", "product_id": product_id})
        if not rows and product_name:
            rows = await _fetch(store, {"platform": "xiaohongshu", "product_name": product_name})
    except Exception as exc:
        return [], [f"检索产品介绍失败：{exc}"]

    chosen, warning = choose_introduction(
        rows,
        source_id=source_id,
        product_id=product_id,
        product_name=product_name,
    )
    warnings = [warning] if warning else []
    _text, truncated = render_introduction(chosen)
    warnings.extend(truncated)
    return [_public_chunk(row) for row in chosen], warnings


async def save_introduction(
    store,
    *,
    title: str,
    text: str,
    product_id: str,
    product_name: str,
    category: str,
) -> tuple[str, int, str]:
    source_id = str(uuid.uuid4())
    created_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    product_name = product_name.strip()
    product_id = (product_id or "").strip()
    if not product_id:
        named = await _fetch(store, {"platform": "xiaohongshu", "product_name": product_name})
        product_id = assign_product_id("", named)
    category = (category or "").strip()
    title = title.strip()
    chunks = chunk_introduction(text)
    for index, chunk in enumerate(chunks):
        await store.aput(
            NAMESPACE,
            f"{source_id}:{index}",
            {
                "text": chunk,
                "search_text": build_search_text(category, product_name, chunk),
                "platform": "xiaohongshu",
                "product_id": product_id,
                "product_name": product_name,
                "category": category,
                "title": title,
                "source_id": source_id,
                "chunk_index": index,
                "created_at": created_at,
            },
        )
    if product_id:
        existing = await _fetch(store, {"platform": "xiaohongshu", "product_id": product_id})
        for row in existing:
            if row.get("source_id") != source_id and row.get("key"):
                await store.adelete(NAMESPACE, row["key"])
    return source_id, len(chunks), product_id


async def list_documents(
    store,
    *,
    q: str = "",
    category: str = "",
    product_id: str = "",
    limit: int = 20,
    offset: int = 0,
) -> tuple[int, list[dict]]:
    filters = {"platform": "xiaohongshu"}
    if (product_id or "").strip():
        filters["product_id"] = product_id.strip()
    if (category or "").strip():
        filters["category"] = category.strip()
    rows = await _fetch(store, filters)
    grouped: dict[str, list[dict]] = {}
    for row in rows:
        grouped.setdefault(row.get("source_id") or "", []).append(row)
    documents = []
    for source_id, chunks in grouped.items():
        if not source_id:
            continue
        first = sorted(chunks, key=lambda item: item.get("chunk_index") or 0)[0]
        documents.append({
            "source_id": source_id,
            "title": first.get("title") or "",
            "product_id": first.get("product_id") or "",
            "product_name": first.get("product_name") or "",
            "category": first.get("category") or "",
            "chunk_count": len(chunks),
            "created_at": first.get("created_at") or "",
        })
    needle = (q or "").strip().lower()
    if needle:
        documents = [
            doc for doc in documents
            if needle in doc["product_name"].lower()
            or needle in doc["title"].lower()
            or needle in doc["product_id"].lower()
        ]
    documents.sort(key=lambda doc: doc["created_at"], reverse=True)
    return len(documents), documents[offset:offset + limit]


async def get_document(store, source_id: str) -> dict | None:
    rows = await _fetch(store, {"platform": "xiaohongshu", "source_id": source_id})
    if not rows:
        return None
    ordered = sorted(rows, key=lambda item: item.get("chunk_index") or 0)
    first = ordered[0]
    text = "\n\n".join(chunk.get("text") or "" for chunk in ordered if chunk.get("text"))
    return {
        "source_id": source_id,
        "title": first.get("title") or "",
        "product_id": first.get("product_id") or "",
        "product_name": first.get("product_name") or "",
        "category": first.get("category") or "",
        "text": text,
        "chunk_count": len(ordered),
        "created_at": first.get("created_at") or "",
    }


async def delete_source(store, source_id: str) -> bool:
    rows = await _fetch(store, {"platform": "xiaohongshu", "source_id": source_id})
    if not rows:
        return False
    for row in rows:
        if row.get("key"):
            await store.adelete(NAMESPACE, row["key"])
    return True


def _split_blank_lines(text: str) -> list[str]:
    parts: list[str] = []
    current: list[str] = []
    for line in text.split("\n"):
        if line.strip():
            current.append(line)
            continue
        if current:
            parts.append("\n".join(current))
            current = []
    if current:
        parts.append("\n".join(current))
    return parts


def _hard_split(paragraph: str) -> list[str]:
    if len(paragraph) <= CHUNK_SIZE:
        return [paragraph]
    step = CHUNK_SIZE - CHUNK_OVERLAP
    chunks = []
    start = 0
    while start < len(paragraph):
        end = start + CHUNK_SIZE
        chunks.append(paragraph[start:end])
        if end >= len(paragraph):
            break
        start += step
    return chunks


def _merge_short(pieces: list[str]) -> list[str]:
    merged: list[str] = []
    buffer = ""
    for piece in pieces:
        if not buffer:
            buffer = piece
            continue
        candidate = f"{buffer}\n\n{piece}"
        if len(candidate) <= CHUNK_SIZE:
            buffer = candidate
        else:
            merged.append(buffer)
            buffer = piece
    if buffer:
        merged.append(buffer)
    return merged


def _sorted_chunks(items: list[dict]) -> list[dict]:
    ordered = sorted(items, key=lambda item: item.get("chunk_index") or 0)
    return ordered[:20]


def _latest_source_id(items: list[dict]) -> str:
    best_id = ""
    best_time = ""
    for item in items:
        created = item.get("created_at") or ""
        if not best_id or created >= best_time:
            best_time = created
            best_id = item.get("source_id") or ""
    return best_id


def _public_chunk(row: dict) -> dict:
    return {
        "key": row.get("key") or "",
        "title": row.get("title") or "",
        "text": row.get("text") or "",
        "product_id": row.get("product_id") or "",
        "category": row.get("category") or "",
        "chunk_index": row.get("chunk_index") or 0,
        "score": row.get("score"),
    }


async def _fetch(store, filters: dict) -> list[dict]:
    rows = []
    offset = 0
    while True:
        batch = await store.asearch(
            NAMESPACE,
            filter=filters,
            limit=PAGE_SIZE,
            offset=offset,
        )
        rows.extend(_row_dict(item) for item in batch)
        if len(batch) < PAGE_SIZE:
            break
        offset += len(batch)
    return rows


def _row_dict(item) -> dict:
    value = item.value or {}
    created = value.get("created_at") or ""
    if not created and getattr(item, "created_at", None) is not None:
        created = item.created_at.isoformat()
    return {
        "key": item.key,
        "source_id": value.get("source_id") or "",
        "product_id": value.get("product_id") or "",
        "product_name": value.get("product_name") or "",
        "category": value.get("category") or "",
        "title": value.get("title") or "",
        "text": value.get("text") or "",
        "created_at": created,
        "chunk_index": value.get("chunk_index") or 0,
        "score": getattr(item, "score", None),
    }
