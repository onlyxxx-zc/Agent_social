"""二维码状态轮换与抖音扫码回传解析。"""
import json
import os
import asyncio
from pathlib import Path
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1 import accounts as accounts_api
from app.platforms import browser, runtime


def test_qr_token_tracks_subsecond_file_replacements(monkeypatch, tmp_path):
    folder = tmp_path / "user" / "douyin"
    folder.mkdir(parents=True)
    qr_path = folder / "qr.png"
    qr_path.write_bytes(b"qr-image")
    monkeypatch.setattr(runtime, "account_dir", lambda _user, _platform: folder)
    runtime.write_status("user", "douyin", "waiting_scan", "请用手机扫码")

    timestamp_ns = 1_796_296_847_123_456_789
    os.utime(qr_path, ns=(timestamp_ns, timestamp_ns))

    status = runtime.read_status("user", "douyin")

    assert status["qr_token"] == str(qr_path.stat().st_mtime_ns)


def test_expired_status_keeps_the_login_failure_detail(monkeypatch, tmp_path):
    folder = tmp_path / "user" / "douyin"
    folder.mkdir(parents=True)
    monkeypatch.setattr(runtime, "account_dir", lambda _user, _platform: folder)
    runtime.write_status("user", "douyin", "expired", "已收到手机扫码，但抖音要求完成账号安全验证")

    status = runtime.read_status("user", "douyin")

    assert status["state"] == "expired"
    assert status["message"] == "已收到手机扫码，但抖音要求完成账号安全验证"


def test_scan_hint_ignores_an_unscanned_qr():
    body = json.dumps({"data": {"status": "new", "scan_app_id": 0}})

    assert browser._scan_hint(body) == ""


def test_login_trace_redacts_qr_and_mfa_tokens_but_keeps_status():
    body = json.dumps({
        "data": {
            "status": "scanned",
            "qrcode": "temporary-qr-value",
            "std_verify_token": "temporary-mfa-value",
            "description": "account verification required",
        }
    })

    safe_body = browser._trace_safe_body(body)

    assert "temporary-qr-value" not in safe_body
    assert "temporary-mfa-value" not in safe_body
    assert "scanned" in safe_body
    assert "account verification required" in safe_body


def test_scan_hint_recognizes_scanned_qr_app_id():
    body = json.dumps({"data": {"status": "new", "scan_app_id": 1}})

    assert browser._scan_hint(body) == "已扫码，请在手机上点确认登录"


def test_scan_hint_recognizes_confirmed_status():
    body = json.dumps({"data": {"status": "confirmed"}})

    assert browser._scan_hint(body) == "已确认登录，正在进入创作者中心"


def test_scan_hint_surfaces_platform_security_verification():
    body = json.dumps({"data": {"account_flow": "verify"}})

    assert browser._scan_hint(body) == "已扫码；抖音要求在 App 内完成账号安全验证"


def test_timeout_message_preserves_mfa_requirement():
    message = browser._login_timeout_message("douyin", "已扫码；抖音要求在 App 内完成账号安全验证")

    assert "已扫码" in message
    assert "账号安全验证" in message


def test_timeout_message_does_not_claim_scan_when_none_was_received():
    message = browser._login_timeout_message("douyin", "请用手机扫码")

    assert "未收到扫码" in message


def test_non_douyin_timeout_message_is_unchanged():
    assert browser._login_timeout_message("wechat", "请用手机扫码") == "二维码已过期，请重新连接"


def test_qr_response_disables_http_caching(monkeypatch, tmp_path):
    folder = tmp_path / "user" / "douyin"
    folder.mkdir(parents=True)
    (folder / "qr.png").write_bytes(b"qr-image")
    monkeypatch.setattr(accounts_api, "account_dir", lambda _user, _platform: folder)
    monkeypatch.setattr(accounts_api, "read_status", lambda *_args: {"state": "waiting_scan"})

    app = FastAPI()
    app.include_router(accounts_api.router)
    app.dependency_overrides[accounts_api.get_current_user] = lambda: SimpleNamespace(id="user")

    with TestClient(app) as client:
        response = client.get("/accounts/douyin/qr?v=1")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store, max-age=0"


def test_douyin_login_launches_a_visible_browser(monkeypatch):
    calls = {}

    class FakeThread:
        def __init__(self, *, target, args, daemon):
            calls.update(target=target, args=args, daemon=daemon)

        def is_alive(self):
            return False

        def start(self):
            calls["started"] = True

    monkeypatch.setattr(accounts_api.threading, "Thread", FakeThread)
    monkeypatch.setattr(accounts_api, "write_status", lambda *_args: None)
    monkeypatch.setattr(
        accounts_api,
        "read_status",
        lambda *_args: {"platform": "douyin", "state": "waiting_scan"},
    )

    result = asyncio.run(accounts_api.start_login("douyin", current_user=SimpleNamespace(id="user")))

    assert result["state"] == "waiting_scan"
    assert calls["args"] == ("user", "douyin", 600, True)
    assert calls["started"] is True


def test_requested_browser_mode_is_passed_to_playwright(monkeypatch, tmp_path):
    calls = {}

    class FakeChromium:
        def launch_persistent_context(self, **kwargs):
            calls.update(kwargs)
            return object()

    playwright = SimpleNamespace(chromium=FakeChromium())
    monkeypatch.setattr(runtime, "_in_container", lambda: True)

    runtime._open_context(playwright, tmp_path / "profile", headless=False)

    assert calls["headless"] is False
    assert "--no-sandbox" in calls["args"]


def test_stale_container_chromium_locks_are_removed(monkeypatch, tmp_path):
    profile = tmp_path / "profile"
    profile.mkdir()
    for name in ("SingletonLock", "SingletonCookie", "SingletonSocket"):
        (profile / name).write_text("stale-link", encoding="utf-8")
    monkeypatch.setattr(runtime, "_in_container", lambda: True)
    monkeypatch.setattr(runtime.socket, "gethostname", lambda: "new-container")
    monkeypatch.setattr(Path, "is_symlink", lambda self: self.name.startswith("Singleton"))
    monkeypatch.setattr(Path, "readlink", lambda self: Path("old-container-543"))
    monkeypatch.setattr(
        Path,
        "resolve",
        lambda self, strict=False: (_ for _ in ()).throw(FileNotFoundError())
        if self.name == "SingletonSocket"
        else self,
    )

    runtime._clear_stale_chromium_lock(profile)

    assert not (profile / "SingletonLock").exists()
    assert not (profile / "SingletonCookie").exists()
    assert not (profile / "SingletonSocket").exists()


def test_active_chromium_lock_is_preserved(monkeypatch, tmp_path):
    profile = tmp_path / "profile"
    profile.mkdir()
    (profile / "SingletonLock").write_text("active-link", encoding="utf-8")
    monkeypatch.setattr(runtime, "_in_container", lambda: True)
    monkeypatch.setattr(runtime.socket, "gethostname", lambda: "current-container")
    monkeypatch.setattr(Path, "is_symlink", lambda self: self.name == "SingletonLock")
    monkeypatch.setattr(Path, "readlink", lambda self: Path("current-container-543"))
    path_exists = Path.exists
    monkeypatch.setattr(
        Path,
        "exists",
        lambda self: True if self.name == "543" and self.parent.name == "proc" else path_exists(self),
    )

    try:
        runtime._clear_stale_chromium_lock(profile)
    except RuntimeError as exc:
        assert "仍在运行" in str(exc)
    else:
        raise AssertionError("active browser lock should be preserved")

    assert (profile / "SingletonLock").exists()


def test_login_browser_ticket_is_single_use_and_requires_a_valid_ticket():
    app = FastAPI()
    app.include_router(accounts_api.router)
    app.dependency_overrides[accounts_api.get_current_user] = lambda: SimpleNamespace(id="user")

    with TestClient(app) as client:
        created = client.post("/accounts/douyin/login-browser-ticket")
        ticket = created.json()["ticket"]
        allowed = client.get("/accounts/login-browser/authorize", headers={"X-Login-Browser-Ticket": ticket})
        replayed = client.get("/accounts/login-browser/authorize", headers={"X-Login-Browser-Ticket": ticket})
        missing = client.get("/accounts/login-browser/authorize")

    assert created.status_code == 200
    assert len(ticket) >= 40
    assert allowed.status_code == 204
    assert replayed.status_code == 403
    assert missing.status_code == 403
