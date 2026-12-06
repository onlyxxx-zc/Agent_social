"""读取创作者导出的表格，并在配置了公众号凭证时补昨日图文数据。"""
import csv
import io
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import httpx
from sqlalchemy import select

from app.core.config import settings
from app.core.db import async_session_factory
from app.models.content_metric import ContentMetric
from app.models.workflow_thread import WorkflowThread
from app.services.publish_prepare import TITLE_LIMITS
from app.services.wechat_official import WeChatApiError, article_summary

COUNT_FIELDS = ("views", "likes", "comments", "favorites", "shares", "follows", "profile_visits")
_FIELDS = set(COUNT_FIELDS) | {"title", "platform", "snapshot_date"}
_ALIASES = {
    "title": {"标题", "笔记标题", "作品名称", "作品标题", "视频标题", "title", "name"},
    "platform": {"平台", "platform"},
    "views": {"播放", "播放量", "阅读", "阅读量", "观看", "观看次数", "阅读次数", "views", "play", "read"},
    "likes": {"点赞", "点赞量", "点赞数", "likes"},
    "comments": {"评论", "评论量", "评论数", "comments"},
    "favorites": {"收藏", "收藏量", "收藏数", "favorites"},
    "shares": {"分享", "分享量", "分享数", "shares"},
    "follows": {"涨粉", "涨粉数", "粉丝增量", "新增粉丝", "follows"},
    "profile_visits": {"主页访问", "主页访问量", "profile_visits"},
    "snapshot_date": {"日期", "统计日期", "发布时间", "发布日期", "date", "snapshot_date"},
}
_PLATFORM_NAMES = {
    "xiaohongshu": "xiaohongshu",
    "xhs": "xiaohongshu",
    "小红书": "xiaohongshu",
    "douyin": "douyin",
    "dy": "douyin",
    "抖音": "douyin",
    "wechat": "wechat",
    "weixin": "wechat",
    "wx": "wechat",
    "公众号": "wechat",
    "微信": "wechat",
}


def metrics_dir() -> Path:
    raw = (settings.platform_metrics_dir or "").strip()
    if raw:
        return Path(raw)
    return Path(__file__).resolve().parents[2] / "data" / "platform_metrics"


def normalize_title(value: str) -> str:
    return " ".join((value or "").split())


def normalize_platform(value: str, fallback: str = "") -> str:
    text = (value or "").strip()
    if not text:
        return fallback
    return _PLATFORM_NAMES.get(text, _PLATFORM_NAMES.get(text.lower(), fallback))


def platform_from_filename(name: str) -> str:
    lowered = name.lower()
    if "小红书" in name or "xiaohongshu" in lowered or re.search(r"(^|[^a-z])xhs([^a-z]|$)", lowered):
        return "xiaohongshu"
    if "抖音" in name or "douyin" in lowered:
        return "douyin"
    if any(word in name for word in ("公众号", "微信")) or "wechat" in lowered or "weixin" in lowered:
        return "wechat"
    return ""


def canonical_header(name: str) -> str | None:
    key = re.sub(r"\s+", "", str(name or "")).strip().lower()
    if not key:
        return None
    for field, aliases in _ALIASES.items():
        if key in aliases or key in {alias.lower() for alias in aliases}:
            return field
    return None


def as_int(value) -> int:
    if value is None or value == "":
        return 0
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return int(value)
    text = str(value).strip().replace(",", "").replace("，", "")
    if not text or text.endswith("%"):
        return 0
    try:
        return int(float(text))
    except ValueError:
        return 0


def as_day(value, fallback: str) -> str:
    if hasattr(value, "strftime") and not isinstance(value, str):
        try:
            return value.strftime("%Y-%m-%d")
        except (TypeError, ValueError):
            return fallback
    text = str(value or "").strip().replace("/", "-").replace(".", "-")
    match = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})", text)
    if not match:
        return fallback
    try:
        return date(int(match.group(1)), int(match.group(2)), int(match.group(3))).isoformat()
    except ValueError:
        return fallback


def titles_match(platform: str, published_title: str, selected_topic: str) -> bool:
    left = normalize_title(published_title)
    right = normalize_title(selected_topic)
    if not left or not right:
        return False
    if left == right:
        return True
    limit = TITLE_LIMITS.get(platform)
    return bool(limit and len(right) > limit and right[:limit] == left)


def choose_thread_id(threads: list[dict], platform: str, title: str) -> str:
    matches = [item for item in threads if titles_match(platform, title, item.get("selected_topic") or "")]
    if not matches:
        return ""
    matches.sort(key=lambda item: item.get("updated_at") or "", reverse=True)
    return matches[0].get("thread_id") or ""


def row_from_mapping(item: dict, fallback_platform: str, fallback_day: str) -> dict | None:
    normalized = {}
    for key, value in item.items():
        field = key if key in _FIELDS else canonical_header(str(key))
        if field and field not in normalized:
            normalized[field] = value
    title = normalize_title(str(normalized.get("title") or ""))[:500]
    if not title:
        return None
    platform = normalize_platform(str(normalized.get("platform") or ""), fallback_platform)
    if not platform:
        return None
    row = {
        "platform": platform,
        "title": title,
        "snapshot_date": as_day(normalized.get("snapshot_date"), fallback_day),
        "source": "",
    }
    for field in COUNT_FIELDS:
        row[field] = as_int(normalized.get(field))
    return row


def _file_day(path: Path) -> str:
    return datetime.fromtimestamp(path.stat().st_mtime).date().isoformat()


def _read_text(path: Path) -> str:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-8", "gbk"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def _rows_from_table(records: list[dict], path: Path) -> list[dict]:
    fallback_platform = platform_from_filename(path.name)
    fallback_day = _file_day(path)
    rows = []
    for record in records:
        row = row_from_mapping(record, fallback_platform, fallback_day)
        if row is None:
            continue
        row["source"] = path.name
        rows.append(row)
    return rows


def load_metric_file(path: Path) -> list[dict]:
    suffix = path.suffix.lower()
    if suffix == ".json":
        payload = json.loads(_read_text(path) or "null")
        if isinstance(payload, dict):
            payload = payload.get("items") or payload.get("data") or []
        if not isinstance(payload, list):
            return []
        records = [item for item in payload if isinstance(item, dict)]
        return _rows_from_table(records, path)
    if suffix == ".csv":
        reader = csv.DictReader(io.StringIO(_read_text(path)))
        return _rows_from_table(list(reader), path)
    if suffix in {".xlsx", ".xlsm"}:
        try:
            from openpyxl import load_workbook
        except ImportError:
            raise RuntimeError("读取 xlsx 需要安装 openpyxl")
        workbook = load_workbook(path, read_only=True, data_only=True)
        sheet = workbook.active
        grid = list(sheet.iter_rows(values_only=True))
        workbook.close()
        if not grid:
            return []
        headers = [str(cell or "").strip() for cell in grid[0]]
        records = []
        for values in grid[1:]:
            records.append({
                headers[index]: value
                for index, value in enumerate(values)
                if index < len(headers) and headers[index]
            })
        return _rows_from_table(records, path)
    return []


def load_metric_files(directory: Path) -> tuple[list[dict], list[str]]:
    rows = []
    skipped = []
    if not directory.is_dir():
        return rows, skipped
    for path in sorted(directory.iterdir()):
        if not path.is_file() or path.name.startswith("~$"):
            continue
        if path.suffix.lower() not in {".json", ".csv", ".xlsx", ".xlsm"}:
            continue
        try:
            rows.extend(load_metric_file(path))
        except Exception as exc:
            skipped.append(f"{path.name}: {exc}")
    return rows, skipped


def rows_from_wechat_summary(items: list[dict], source: str = "wechat") -> list[dict]:
    rows = []
    for item in items:
        title = normalize_title(str(item.get("title") or ""))[:500]
        if not title:
            continue
        rows.append({
            "platform": "wechat",
            "title": title,
            "snapshot_date": as_day(item.get("ref_date"), date.today().isoformat()),
            "views": as_int(item.get("int_page_read_count")),
            "likes": 0,
            "comments": 0,
            "favorites": as_int(item.get("add_to_fav_count")),
            "shares": as_int(item.get("share_count")),
            "follows": 0,
            "profile_visits": 0,
            "source": source,
        })
    return rows


def assign_threads(rows: list[dict], threads: list[dict]) -> int:
    matched = 0
    grouped = {}
    for thread in threads:
        platform = normalize_platform(thread.get("content_style") or "", "xiaohongshu")
        grouped.setdefault(platform, []).append(thread)
    for row in rows:
        thread_id = choose_thread_id(grouped.get(row["platform"], []), row["platform"], row["title"])
        row["thread_id"] = thread_id
        if thread_id:
            matched += 1
    return matched


def metric_payload(row: ContentMetric) -> dict:
    payload = {
        "thread_id": row.thread_id or "",
        "platform": row.platform,
        "title": row.title,
        "snapshot_date": row.snapshot_date,
        "source": row.source or "",
    }
    for field in COUNT_FIELDS:
        payload[field] = getattr(row, field) or 0
    return payload


def _delta(latest: dict, previous: dict) -> dict:
    return {field: latest[field] - previous[field] for field in COUNT_FIELDS}


async def _thread_index(session) -> list[dict]:
    records = (await session.execute(select(WorkflowThread))).scalars().all()
    return [
        {
            "thread_id": row.thread_id,
            "content_style": row.content_style,
            "selected_topic": row.selected_topic or "",
            "updated_at": row.updated_at.isoformat() if row.updated_at else "",
        }
        for row in records
    ]


async def save_metric_rows(session, rows: list[dict]) -> int:
    threads = await _thread_index(session)
    matched = assign_threads(rows, threads)
    now = datetime.now(timezone.utc)
    for row in rows:
        existing = (await session.execute(
            select(ContentMetric).where(
                ContentMetric.platform == row["platform"],
                ContentMetric.title == row["title"],
                ContentMetric.snapshot_date == row["snapshot_date"],
            )
        )).scalar_one_or_none()
        if existing is None:
            session.add(ContentMetric(
                thread_id=row.get("thread_id") or "",
                platform=row["platform"],
                title=row["title"],
                snapshot_date=row["snapshot_date"],
                # 浏览器采集回来的行不一定带齐所有字段，缺的按 0 算
                views=row.get("views") or 0,
                likes=row.get("likes") or 0,
                comments=row.get("comments") or 0,
                favorites=row.get("favorites") or 0,
                shares=row.get("shares") or 0,
                follows=row.get("follows") or 0,
                profile_visits=row.get("profile_visits") or 0,
                source=row.get("source") or "",
                updated_at=now,
            ))
            continue
        existing.thread_id = row.get("thread_id") or existing.thread_id or ""
        for field in COUNT_FIELDS:
            setattr(existing, field, row.get(field) or 0)
        existing.source = row.get("source") or existing.source
        existing.updated_at = now
    return matched


async def metrics_for_thread(session, thread_id: str) -> dict:
    rows = (await session.execute(
        select(ContentMetric)
        .where(ContentMetric.thread_id == thread_id)
        .order_by(ContentMetric.snapshot_date.desc(), ContentMetric.id.desc())
    )).scalars().all()
    latest = metric_payload(rows[0]) if rows else None
    previous = metric_payload(rows[1]) if len(rows) > 1 else None
    return {
        "thread_id": thread_id,
        "latest": latest,
        "previous": previous,
        "delta": _delta(latest, previous) if latest and previous else None,
    }


async def _wechat_rows() -> tuple[list[dict], str]:
    appid = (settings.wechat_app_id or "").strip()
    secret = (settings.wechat_app_secret or "").strip()
    if not appid or not secret:
        return [], ""
    day = (date.today() - timedelta(days=1)).isoformat()
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            items = await article_summary(client, appid, secret, day)
    except (WeChatApiError, httpx.HTTPError) as exc:
        return [], str(exc)
    return rows_from_wechat_summary(items), ""


async def import_platform_metrics(directory: Path | None = None) -> dict:
    folder = directory or metrics_dir()
    folder.mkdir(parents=True, exist_ok=True)
    rows, skipped = load_metric_files(folder)
    wechat_rows, wechat_error = await _wechat_rows()
    rows.extend(wechat_rows)
    async with async_session_factory() as session:
        matched = await save_metric_rows(session, rows)
        await session.commit()
    return {
        "rows": len(rows),
        "matched": matched,
        "skipped": skipped,
        "directory": str(folder),
        "wechat_error": wechat_error,
    }
