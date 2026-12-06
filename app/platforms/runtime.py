"""本机 Chromium 会话。同一时间只开一个浏览器，避免登录目录被占用。"""
import json
import os
import re
import socket
import threading
from datetime import datetime, timezone
from pathlib import Path

_LOCKS: dict[str, threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()

PLATFORMS = ("xiaohongshu", "douyin", "wechat")
PLATFORM_LABELS = {
    "xiaohongshu": "小红书",
    "douyin": "抖音",
    "wechat": "微信公众号",
}


def sessions_root() -> Path:
    return Path(__file__).resolve().parents[2] / "data" / "platform_sessions"


def safe_user_id(user_id: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]", "_", user_id or "")
    return cleaned[:80]


def account_dir(user_id: str, platform: str) -> Path:
    if platform not in PLATFORMS:
        raise ValueError("未知平台")
    user = safe_user_id(user_id)
    if not user:
        raise ValueError("缺少用户")
    return sessions_root() / user / platform


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


def read_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_status(user_id: str, platform: str) -> dict:
    status = read_json(account_dir(user_id, platform) / "status.json")
    state = status.get("state") or "disconnected"
    if state not in {"disconnected", "waiting_scan", "connected", "expired", "error"}:
        state = "disconnected"
    qr_path = account_dir(user_id, platform) / "qr.png"
    stale = state == "waiting_scan" and _stale(status.get("updated_at") or "")
    if stale:
        state = "expired"
    message = status.get("message") or ""
    if stale:
        message = "登录等待超时，请重新连接"
    elif state == "expired" and not message:
        message = "二维码已过期，请重新连接"
    return {
        "platform": platform,
        "label": PLATFORM_LABELS[platform],
        "state": state,
        "message": message,
        "updated_at": status.get("updated_at") or "",
        "has_qr": qr_path.is_file(),
        # QR codes can rotate in quick succession. Keep sub-second precision so
        # the UI never mistakes a newly written image for the previous one.
        "qr_token": str(qr_path.stat().st_mtime_ns) if qr_path.is_file() else "",
    }


def _stale(updated_at: str, limit_seconds: int = 420) -> bool:
    """等待扫码超过等待窗口还没结果，说明线程早没了，别再让页面显示旧二维码。"""
    if not updated_at:
        return True
    try:
        moment = datetime.fromisoformat(updated_at)
    except ValueError:
        return True
    return (datetime.now(timezone.utc) - moment).total_seconds() > limit_seconds


def reset_pending_logins() -> int:
    """进程重启时清掉上一次遗留的等待扫码状态。"""
    root = sessions_root()
    if not root.is_dir():
        return 0
    cleared = 0
    for path in root.glob("*/*/status.json"):
        data = read_json(path)
        if data.get("state") == "waiting_scan":
            write_json(path, {
                "state": "expired",
                "message": "上次登录已中断，请重新连接",
                "updated_at": now_iso(),
            })
            cleared += 1
    return cleared


def write_status(user_id: str, platform: str, state: str, message: str = "") -> None:
    write_json(account_dir(user_id, platform) / "status.json", {
        "state": state,
        "message": message,
        "updated_at": now_iso(),
    })


def _in_container() -> bool:
    return Path("/.dockerenv").is_file()


def _open_context(playwright, profile: Path, *, headless: bool = True, display: str | None = None):
    """容器里用镜像自带的 Chromium。本机 Windows 优先用 Edge 或 Chrome。"""
    args = ["--disable-dev-shm-usage", "--disable-gpu", "--disable-blink-features=AutomationControlled"]
    if _in_container():
        args.extend(["--no-sandbox", "--disable-setuid-sandbox"])
    options = {
        "user_data_dir": str(profile),
        "headless": headless,
        "viewport": {"width": 1280, "height": 900},
        "locale": "zh-CN",
        "timezone_id": "Asia/Shanghai",
        "user_agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "args": args,
    }
    if display:
        options["env"] = {**os.environ, "DISPLAY": display}
        args.extend(["--window-position=0,0", "--window-size=1360,960"])
    channels = (None,) if _in_container() else ("msedge", "chrome", None)
    errors = []
    for channel in channels:
        try:
            kwargs = dict(options)
            if channel:
                kwargs["channel"] = channel
            return playwright.chromium.launch_persistent_context(**kwargs)
        except Exception as exc:
            errors.append(str(exc))
    detail = errors[-1] if errors else "没有可用的浏览器"
    if _in_container():
        lead = "容器里没有可用的浏览器，扫码连接打不开。"
    else:
        lead = "没有找到 Edge、Chrome，也没有可用的 Chromium。"
    raise RuntimeError(f"{lead} {detail}")


def _profile_lock(profile: Path) -> threading.Lock:
    key = str(profile.resolve())
    with _LOCKS_GUARD:
        lock = _LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _LOCKS[key] = lock
        return lock


def _clear_stale_chromium_lock(profile: Path) -> None:
    """Remove Chrome's stale Linux singleton links after a container restart."""
    if not _in_container():
        return
    lock_path = profile / "SingletonLock"
    if not lock_path.is_symlink():
        return
    try:
        owner, pid_text = lock_path.readlink().name.rsplit("-", 1)
        pid = int(pid_text)
    except (OSError, ValueError):
        return

    socket_path = profile / "SingletonSocket"
    try:
        socket_target = socket_path.resolve(strict=True) if socket_path.is_symlink() else None
    except OSError:
        socket_target = None

    if (owner == socket.gethostname() and Path(f"/proc/{pid}").exists()) or socket_target:
        raise RuntimeError("抖音登录浏览器仍在运行，请先关闭旧登录窗口再重试")

    for name in ("SingletonLock", "SingletonCookie", "SingletonSocket"):
        stale_path = profile / name
        try:
            if stale_path.is_symlink() or stale_path.is_file():
                stale_path.unlink()
        except OSError:
            continue


def run_browser(profile: Path, worker, *, headless: bool = True, display: str | None = None):
    """在持久化目录里打开浏览器，把页面交给 worker。不同平台各用一把锁。"""
    from playwright.sync_api import sync_playwright

    profile.mkdir(parents=True, exist_ok=True)
    with _profile_lock(profile):
        _clear_stale_chromium_lock(profile)
        with sync_playwright() as playwright:
            context = _open_context(playwright, profile, headless=headless, **({"display": display} if display else {}))
            context.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            try:
                page = context.pages[0] if context.pages else context.new_page()
                return worker(page)
            finally:
                context.close()
