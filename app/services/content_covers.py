"""运营台内容的封面匹配与手动指定：统一用素材库里的产品图。"""
import re
from pathlib import Path

from sqlalchemy import func, select

from app.core.db import async_session_factory
from app.graph.assets import asset_public_url
from app.models.product_asset import ProductAsset
from app.models.workflow_thread import WorkflowThread
from app.platforms.runtime import read_json, safe_user_id, sessions_root, write_json
from app.services.platform_metrics import normalize_platform, normalize_title, titles_match

_ROLE_ORDER = {"cover": 0, "product": 1, "detail": 2, "scene": 3}
_GENERIC_TWO_CHAR_SUFFIXES = frozenset({"套装", "系列", "礼盒", "组合", "款式", "单品", "新款", "好物"})
_PUNCT_RE = re.compile(r"[\s\W_]+")


def canonical_platform(platform: str) -> str:
    raw = (platform or "").strip().lower()
    if raw == "bilibili":
        return "bilibili"
    return normalize_platform(raw, raw)


def cover_key(platform: str, title: str) -> str:
    plat = canonical_platform(platform)
    norm_title = normalize_title(title)
    if not plat or not norm_title:
        return ""
    return f"{plat}::{norm_title}"


def covers_path(user_id: str) -> Path:
    return sessions_root() / safe_user_id(user_id) / "covers.json"


def load_cover_overrides(user_id: str) -> dict[str, str]:
    raw = read_json(covers_path(user_id))
    if not isinstance(raw, dict):
        return {}
    return {
        str(key): str(val).strip()
        for key, val in raw.items()
        if isinstance(key, str) and isinstance(val, str) and val.strip()
    }


def save_cover_override(user_id: str, platform: str, title: str, asset_id: str) -> dict[str, str]:
    key = cover_key(platform, title)
    if not key:
        return load_cover_overrides(user_id)
    overrides = load_cover_overrides(user_id)
    cleaned = (asset_id or "").strip()
    if cleaned:
        overrides[key] = cleaned
    else:
        overrides.pop(key, None)
    write_json(covers_path(user_id), overrides)
    return overrides


def _compact(text: str) -> str:
    return _PUNCT_RE.sub("", (text or "").lower())


def _longest_common_substring(left: str, right: str) -> str:
    if not left or not right:
        return ""
    best = ""
    rows = len(left)
    cols = len(right)
    prev = [0] * (cols + 1)
    for i in range(1, rows + 1):
        curr = [0] * (cols + 1)
        ch = left[i - 1]
        for j in range(1, cols + 1):
            if ch == right[j - 1]:
                curr[j] = prev[j - 1] + 1
                if curr[j] > len(best):
                    best = left[i - curr[j] : i]
        prev = curr
    return best


def pick_preferred_asset(assets: list[dict]) -> dict | None:
    if not assets:
        return None
    ordered = sorted(
        assets,
        key=lambda item: (
            _ROLE_ORDER.get((item.get("role") or "product").lower(), 9),
            item.get("asset_id") or "",
        ),
    )
    return ordered[0]


def _group_assets_by_product(assets: list[dict]) -> list[tuple[str, str, dict]]:
    """每个产品只挑一张最具代表性的主图（优先 cover -> product）。"""
    groups: dict[str, list[dict]] = {}
    for item in assets:
        key = (item.get("product_id") or item.get("product_name") or item.get("asset_id") or "").strip()
        if not key:
            continue
        groups.setdefault(key, []).append(item)
    representatives: list[tuple[str, str, dict]] = []
    for group in groups.values():
        chosen = pick_preferred_asset(group)
        if chosen is None:
            continue
        representatives.append((
            (chosen.get("product_id") or "").strip(),
            (chosen.get("product_name") or "").strip(),
            chosen,
        ))
    return representatives


def match_asset_by_text(text: str, assets: list[dict]) -> dict | None:
    """用产品名或产品编号在文案/标题里找最贴合的产品图，避免误匹配无关标题。"""
    raw = (text or "").strip()
    if not raw or not assets:
        return None
    compact_text = _compact(raw)
    if not compact_text:
        return None
    lowered = raw.lower()
    best_score = 0
    best_asset: dict | None = None

    for product_id, product_name, asset in _group_assets_by_product(assets):
        score = 0
        pid = product_id.strip().lower()
        compact_name = _compact(product_name)
        if pid and len(pid) >= 3 and pid in lowered:
            score = max(score, 1200 + len(pid))
        if compact_name and len(compact_name) >= 2:
            if compact_name == compact_text:
                score = max(score, 2000 + len(compact_name))
            elif compact_name in compact_text:
                score = max(score, 1000 + len(compact_name))
            else:
                lcs = _longest_common_substring(compact_text, compact_name)
                lcs_len = len(lcs)
                unique_chars = set(compact_name)
                char_hits = sum(1 for ch in unique_chars if ch in compact_text)
                if lcs_len >= 3:
                    score = max(score, 300 + lcs_len * 40 + char_hits * 10)
                elif lcs_len == 2:
                    suffix_match = compact_name.endswith(lcs) and lcs not in _GENERIC_TWO_CHAR_SUFFIXES
                    if char_hits >= 3 or suffix_match:
                        score = max(score, 150 + char_hits * 20 + (30 if suffix_match else 0))
        if score > best_score:
            best_score = score
            best_asset = asset
    return best_asset


def _thread_matches(platform: str, title: str, thread: dict) -> bool:
    topic = thread.get("selected_topic") or ""
    if titles_match(platform, title, topic):
        return True
    left = _compact(title)
    right = _compact(topic)
    if not left or not right:
        return False
    if left == right:
        return True
    if len(left) >= 6 and right.startswith(left):
        return True
    return False


def match_thread_for_content(platform: str, title: str, threads: list[dict]) -> dict | None:
    if not title or not threads:
        return None
    plat = canonical_platform(platform)
    same_platform = [
        item for item in threads
        if canonical_platform(item.get("content_style") or "") == plat and _thread_matches(plat, title, item)
    ]
    if same_platform:
        same_platform.sort(key=lambda item: item.get("updated_at") or "", reverse=True)
        return same_platform[0]
    any_platform = [item for item in threads if _thread_matches(plat, title, item)]
    if any_platform:
        any_platform.sort(key=lambda item: item.get("updated_at") or "", reverse=True)
        return any_platform[0]
    return None


def match_product_asset_for_content(
    platform: str,
    title: str,
    *,
    manual_asset_id: str,
    threads: list[dict],
    assets: list[dict],
) -> dict | None:
    if not assets:
        return None
    by_id = {item["asset_id"]: item for item in assets if item.get("asset_id")}

    # 1. 手动指定的产品图优先
    manual_id = (manual_asset_id or "").strip()
    if manual_id and manual_id in by_id:
        return {**by_id[manual_id], "source": "manual"}

    # 2. 通过已发布的工作流笔记关联到对应产品
    thread = match_thread_for_content(platform, title, threads)
    if thread is not None:
        product_name = (thread.get("product_name") or "").strip()
        if product_name:
            exact = [
                item for item in assets
                if (item.get("product_name") or "").strip() == product_name
                or (item.get("product_id") or "").strip().lower() == product_name.lower()
            ]
            chosen = pick_preferred_asset(exact) or match_asset_by_text(product_name, assets)
            if chosen is not None:
                return {**chosen, "source": "thread"}

    # 3. 退回到按标题关键词匹配产品图
    fallback = match_asset_by_text(title, assets)
    if fallback is not None:
        return {**fallback, "source": "matched"}
    return None


async def list_product_assets(session) -> list[dict]:
    stored = func.coalesce(func.octet_length(ProductAsset.content), 0)
    statement = (
        select(
            ProductAsset.asset_id,
            ProductAsset.product_id,
            ProductAsset.product_name,
            ProductAsset.role,
            ProductAsset.url,
            ProductAsset.file_path,
            (stored > 0).label("has_content"),
        )
        .order_by(ProductAsset.product_id, ProductAsset.created_at, ProductAsset.asset_id)
    )
    rows = (await session.execute(statement)).all()
    items = []
    for row in rows:
        public_url = asset_public_url(
            row.asset_id,
            row.file_path or "",
            row.url or "",
            has_content=bool(row.has_content),
        )
        if not public_url:
            continue
        items.append({
            "asset_id": row.asset_id,
            "product_id": row.product_id or "",
            "product_name": row.product_name or "",
            "role": row.role or "product",
            "url": public_url,
        })
    items.sort(
        key=lambda item: (
            item["product_id"] or "zzzz",
            _ROLE_ORDER.get((item["role"] or "product").lower(), 9),
            item["asset_id"],
        )
    )
    return items


async def _user_threads(session, user_id: str) -> list[dict]:
    rows = (
        await session.execute(
            select(WorkflowThread).where(WorkflowThread.user_id == str(user_id))
        )
    ).scalars().all()
    return [
        {
            "thread_id": row.thread_id,
            "product_name": row.product_name or "",
            "content_style": row.content_style or "",
            "selected_topic": row.selected_topic or "",
            "updated_at": row.updated_at.isoformat() if row.updated_at else "",
        }
        for row in rows
    ]


async def list_available_product_covers() -> list[dict]:
    async with async_session_factory() as session:
        return await list_product_assets(session)


async def resolve_covers_for_rows(user_id: str, platform: str, rows: list[dict]) -> dict[str, dict]:
    if not rows:
        return {}
    plat = canonical_platform(platform)
    overrides = load_cover_overrides(user_id)
    async with async_session_factory() as session:
        assets = await list_product_assets(session)
        threads = await _user_threads(session, user_id)
    resolved: dict[str, dict] = {}
    for row in rows:
        title = normalize_title(row.get("title") or "")
        if not title or title in resolved:
            continue
        key = cover_key(plat, title)
        hit = match_product_asset_for_content(
            plat,
            title,
            manual_asset_id=overrides.get(key, ""),
            threads=threads,
            assets=assets,
        )
        if hit is not None:
            resolved[title] = hit
    return resolved


async def resolve_covers_for_mixed_rows(user_id: str, rows: list[dict]) -> dict[str, dict]:
    """给多平台混合列表（/api/v1/ops/contents）一次性补齐封面。"""
    if not rows:
        return {}
    overrides = load_cover_overrides(user_id)
    async with async_session_factory() as session:
        assets = await list_product_assets(session)
        threads = await _user_threads(session, user_id)
    resolved: dict[str, dict] = {}
    for row in rows:
        plat = canonical_platform(row.get("platform") or "")
        title = normalize_title(row.get("title") or "")
        key = cover_key(plat, title)
        if not key or key in resolved:
            continue
        hit = match_product_asset_for_content(
            plat,
            title,
            manual_asset_id=overrides.get(key, ""),
            threads=threads,
            assets=assets,
        )
        if hit is not None:
            resolved[key] = hit
    return resolved


async def set_content_cover(user_id: str, platform: str, title: str, asset_id: str = "") -> dict:
    plat = canonical_platform(platform)
    norm_title = normalize_title(title)
    if not plat or not norm_title:
        raise ValueError("缺少平台或内容标题")
    cleaned_id = (asset_id or "").strip()
    async with async_session_factory() as session:
        assets = await list_product_assets(session)
        threads = await _user_threads(session, user_id)
    if cleaned_id and not any(item["asset_id"] == cleaned_id for item in assets):
        raise LookupError("素材库里没有这张产品图")
    overrides = save_cover_override(user_id, plat, norm_title, cleaned_id)
    key = cover_key(plat, norm_title)
    hit = match_product_asset_for_content(
        plat,
        norm_title,
        manual_asset_id=overrides.get(key, ""),
        threads=threads,
        assets=assets,
    )
    return {
        "cover": hit["url"] if hit else None,
        "coverAssetId": hit["asset_id"] if hit else "",
        "coverProductName": hit["product_name"] if hit else "",
        "coverSource": hit["source"] if hit else "",
    }
