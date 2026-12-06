"""按已连接的账号采集，并整理成运营台要用的总览。"""
from datetime import date

from app.platforms.browser import run_collect
from app.platforms.normalize import review_split, within_days
from app.platforms.runtime import PLATFORMS, now_iso, read_status, safe_user_id, sessions_root, write_json, read_json


def overview_path(user_id: str):
    return sessions_root() / safe_user_id(user_id) / "overview.json"


def load_overview(user_id: str) -> dict:
    data = read_json(overview_path(user_id))
    contents = data.get("contents") if isinstance(data.get("contents"), list) else []
    accounts = data.get("accounts") if isinstance(data.get("accounts"), dict) else {}
    return {
        "collected_at": data.get("collected_at") or "",
        "accounts": accounts,
        "contents": contents,
    }


def summarize(user_id: str, days: int = 30) -> dict:
    payload = load_overview(user_id)
    contents = [item for item in payload["contents"] if within_days(item.get("snapshot_date") or "", days)]
    totals = {"views": 0, "likes": 0, "comments": 0, "favorites": 0, "shares": 0, "follows": 0}
    for item in contents:
        for key in totals:
            totals[key] += int(item.get(key) or 0)
    fans = 0
    for account in payload["accounts"].values():
        if isinstance(account, dict):
            fans += int(account.get("fans") or 0)
    return {
        "collected_at": payload["collected_at"],
        "days": days,
        "fans": fans,
        "contents": len(contents),
        **totals,
        "accounts": [
            {
                "platform": platform,
                **read_status(user_id, platform),
                **(payload["accounts"].get(platform) or {}),
            }
            for platform in PLATFORMS
        ],
    }


def list_contents(user_id: str, days: int = 30) -> list[dict]:
    payload = load_overview(user_id)
    rows = [item for item in payload["contents"] if within_days(item.get("snapshot_date") or "", days)]
    return sorted(rows, key=lambda item: item.get("snapshot_date") or "", reverse=True)


def review(user_id: str, days: int = 7) -> dict:
    return review_split(load_overview(user_id)["contents"], days)


def collect_user(user_id: str) -> dict:
    previous = load_overview(user_id)["contents"]
    accounts = {}
    contents = []
    rows = []
    ok_platforms = set()
    for platform in PLATFORMS:
        if read_status(user_id, platform)["state"] != "connected":
            accounts[platform] = {"fans": 0, "error": "未连接"}
            continue
        try:
            collected = run_collect(user_id, platform)
        except Exception as exc:
            accounts[platform] = {"fans": 0, "error": str(exc)[:180]}
            # 这个平台没采到，别把上次的数据丢掉
            contents.extend([item for item in previous if item.get("platform") == platform])
            continue
        ok_platforms.add(platform)
        accounts[platform] = {
            "fans": collected.get("fans") or 0,
            "reads": collected.get("reads") or 0,
            "likes": collected.get("likes") or 0,
            "comments": collected.get("comments") or 0,
            "error": "",
        }
        for item in collected.get("contents") or []:
            item["snapshot_date"] = item.get("snapshot_date") or date.today().isoformat()
            contents.append(item)
            rows.append(item)
    if not ok_platforms and previous:
        # 一个平台都没采到，保留上一次的结果，不要写空覆盖
        return {"rows": rows, "accounts": accounts, "kept_previous": True}
    payload = {"collected_at": now_iso(), "accounts": accounts, "contents": contents}
    write_json(overview_path(user_id), payload)
    return {"rows": rows, "accounts": accounts}


def collect_all() -> list[tuple[str, dict]]:
    root = sessions_root()
    if not root.is_dir():
        return []
    results = []
    for folder in root.iterdir():
        if folder.is_dir() and safe_user_id(folder.name) == folder.name:
            results.append((folder.name, collect_user(folder.name)))
    return results
