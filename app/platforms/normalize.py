"""把创作者后台返回的内容整理成统一字段。不打开浏览器。"""
from datetime import date, datetime, timedelta

COUNT_KEYS = {
    "views": ("read", "views", "plays", "play_count", "view_count", "read_count", "int_page_read_count"),
    "likes": ("likes", "like", "like_count", "digg_count", "liked_count"),
    "comments": ("comments", "comment", "comment_count", "comments_count"),
    "favorites": ("collects", "favorites", "collect", "collect_count", "fav_count", "collected_count"),
    "shares": ("shares", "share", "share_count", "shared_count"),
    "follows": ("fansGain", "fans_gain", "follow", "follows", "new_fans", "follow_count"),
    "profile_visits": ("profile_visits", "profile_visit", "home_visit", "visit_count"),
}
# 小红书笔记管理接口用的是 display_title / view_count / comments_count / collected_count / time
TITLE_KEYS = ("title", "display_title", "desc", "aweme_title", "note_title", "item_title")
DATE_KEYS = ("postDate", "date", "publish_time", "create_time", "published_at", "time")
FANS_KEYS = ("fans", "follower_count", "follower", "total_fans", "fans_count")
_ALL_COUNT_KEYS = {key for keys in COUNT_KEYS.values() for key in keys}


def as_int(value) -> int:
    if isinstance(value, bool) or value is None or value == "":
        return 0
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
    if isinstance(value, (int, float)) and value > 10_000_000:
        try:
            stamp = value / 1000 if value > 10_000_000_000 else value
            return datetime.fromtimestamp(stamp).date().isoformat()
        except (OSError, OverflowError, ValueError):
            return fallback
    text = str(value or "").strip().replace("/", "-").replace(".", "-")
    if len(text) >= 10 and text[4] == "-" and text[7] == "-":
        try:
            return date.fromisoformat(text[:10]).isoformat()
        except ValueError:
            return fallback
    return fallback


def _first(item: dict, keys: tuple[str, ...]):
    for key in keys:
        if item.get(key) not in (None, ""):
            return item.get(key)
    return None


def content_from_item(platform: str, item: dict, fallback_day: str) -> dict | None:
    title = str(_first(item, TITLE_KEYS) or "").strip()
    if not title:
        return None
    # 认字段形状，而不是认数字：刚发布的笔记各项还是 0，也要收进来
    if not any(key in item for key in _ALL_COUNT_KEYS):
        return None
    counts = {name: as_int(_first(item, keys)) for name, keys in COUNT_KEYS.items()}
    return {
        "platform": platform,
        "title": " ".join(title.split())[:500],
        "snapshot_date": as_day(_first(item, DATE_KEYS), fallback_day),
        "source": "browser",
        **counts,
    }


def harvest_contents(platform: str, payload, fallback_day: str) -> list[dict]:
    found = []
    seen = set()

    def walk(node) -> None:
        if isinstance(node, dict):
            row = content_from_item(platform, node, fallback_day)
            if row and (row["platform"], row["title"]) not in seen:
                seen.add((row["platform"], row["title"]))
                found.append(row)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(payload)
    return found


def harvest_fans(payload) -> int:
    best = 0

    def walk(node) -> None:
        nonlocal best
        if isinstance(node, dict):
            for key in FANS_KEYS:
                best = max(best, as_int(node.get(key)))
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(payload)
    return best


def within_days(snapshot_date: str, days: int, today: date | None = None) -> bool:
    today = today or date.today()
    try:
        moment = date.fromisoformat(snapshot_date)
    except ValueError:
        return False
    return today - timedelta(days=days) <= moment <= today


def review_split(contents: list[dict], days: int = 7, today: date | None = None) -> dict:
    recent = [item for item in contents if within_days(item.get("snapshot_date") or "", days, today)]

    def score(item: dict) -> int:
        return item.get("views", 0) + item.get("likes", 0) * 2 + item.get("comments", 0) * 3 + item.get("favorites", 0)

    ordered = sorted(recent, key=score, reverse=True)
    if len(ordered) <= 1:
        top, bottom = ordered, []
    else:
        bottom_count = min(3, len(ordered) // 2)
        top = ordered[:len(ordered) - bottom_count][:3]
        bottom = list(reversed(ordered[-bottom_count:]))
    return {"days": days, "top": top, "bottom": bottom}
