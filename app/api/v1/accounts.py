"""平台账号登录。二维码由本机浏览器截下来，交给当前用户扫。"""
import secrets
import threading
import time

from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.responses import FileResponse, Response

from app.dependencies.auth import get_current_user
from app.models.user import User
from app.platforms.browser import login_and_wait
from app.platforms.publish_desktop import consume_ticket, issue_ticket
from app.platforms.runtime import PLATFORMS, account_dir, read_status, write_status

router = APIRouter(prefix="/accounts", tags=["Accounts"])
_THREADS: dict[tuple[str, str], threading.Thread] = {}
_LOGIN_BROWSER_TICKETS: dict[str, float] = {}
_LOGIN_BROWSER_TICKETS_LOCK = threading.Lock()


def _platform(platform: str) -> str:
    if platform not in PLATFORMS:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="没有这个平台")
    return platform


@router.get("")
async def list_accounts(current_user: User = Depends(get_current_user)) -> dict:
    user_id = str(current_user.id)
    return {"accounts": [read_status(user_id, platform) for platform in PLATFORMS]}


@router.post("/douyin/login-browser-ticket")
async def create_douyin_login_browser_ticket(current_user: User = Depends(get_current_user)) -> dict:
    """Issue a short-lived, single-use ticket for the authenticated VNC viewer."""
    now = time.monotonic()
    ticket = secrets.token_urlsafe(32)
    with _LOGIN_BROWSER_TICKETS_LOCK:
        for expired in [key for key, deadline in _LOGIN_BROWSER_TICKETS.items() if deadline <= now]:
            _LOGIN_BROWSER_TICKETS.pop(expired, None)
        _LOGIN_BROWSER_TICKETS[ticket] = now + 120
    return {"ticket": ticket}


@router.get("/login-browser/authorize", include_in_schema=False)
async def authorize_douyin_login_browser(ticket: str = Header(default="", alias="X-Login-Browser-Ticket")) -> Response:
    """Authorize one Nginx-proxied VNC WebSocket upgrade."""
    now = time.monotonic()
    with _LOGIN_BROWSER_TICKETS_LOCK:
        deadline = _LOGIN_BROWSER_TICKETS.pop(ticket, 0) if ticket else 0
    if deadline <= now:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="登录窗口凭证已失效，请重开窗口")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/douyin/publish-browser-ticket")
async def create_douyin_publish_browser_ticket(current_user: User = Depends(get_current_user)) -> dict:
    ticket = issue_ticket(str(current_user.id))
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="当前没有等待短信验证的抖音发布。请回发布结果页查看。")
    return {"ticket": ticket}


@router.get("/publish-browser/authorize", include_in_schema=False)
async def authorize_douyin_publish_browser(ticket: str = Header(default="", alias="X-Publish-Browser-Ticket")) -> Response:
    if not consume_ticket(ticket):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{platform}")
async def account_status(platform: str, current_user: User = Depends(get_current_user)) -> dict:
    return read_status(str(current_user.id), _platform(platform))


@router.get("/{platform}/qr")
async def account_qr(platform: str, current_user: User = Depends(get_current_user)):
    name = _platform(platform)
    user_id = str(current_user.id)
    folder = account_dir(user_id, name)
    login_qr = folder / "qr.png"
    publish_qr = folder / "publish_qr.png"
    current = read_status(user_id, name)
    qr = publish_qr if current["state"] == "connected" and publish_qr.is_file() else login_qr
    if not qr.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="还没有二维码")
    return FileResponse(
        qr,
        media_type="image/png",
        headers={"Cache-Control": "no-store, max-age=0"},
    )


@router.post("/{platform}/login")
async def start_login(platform: str, current_user: User = Depends(get_current_user)) -> dict:
    name = _platform(platform)
    user_id = str(current_user.id)
    key = (user_id, name)
    running = _THREADS.get(key)
    if running and running.is_alive():
        return read_status(user_id, name)
    interactive_browser = name == "douyin"
    opening_message = "正在启动独立登录浏览器" if interactive_browser else "正在打开登录页"
    write_status(user_id, name, "waiting_scan", opening_message)
    wait_seconds = 600 if interactive_browser else 300
    worker = threading.Thread(
        target=login_and_wait,
        args=(user_id, name, wait_seconds, interactive_browser),
        daemon=True,
    )
    _THREADS[key] = worker
    worker.start()
    return read_status(user_id, name)
