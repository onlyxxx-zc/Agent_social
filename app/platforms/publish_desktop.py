"""Isolated desktop for a Douyin publish requiring the account owner's action."""
from contextlib import contextmanager
from dataclasses import dataclass, field
import os
import secrets
import select
import signal
import socket
import subprocess
import threading
import time


@dataclass
class _Desktop:
    owner: str
    thread_id: str
    waiting: bool = False
    tickets: dict[str, float] = field(default_factory=dict)

    def request_verification(self, needed: bool) -> None:
        with _lock:
            self.waiting = needed
            if not needed:
                self.tickets.clear()


_lock = threading.Lock()
_desktop: _Desktop | None = None


def verification_pending(owner: str, thread_id: str) -> bool:
    with _lock:
        return bool(_desktop and _desktop.owner == owner and _desktop.thread_id == thread_id and _desktop.waiting)


def issue_ticket(owner: str) -> str | None:
    with _lock:
        if _desktop is None or _desktop.owner != owner or not _desktop.waiting:
            return None
        now = time.monotonic()
        _desktop.tickets = {key: end for key, end in _desktop.tickets.items() if end > now}
        key = secrets.token_urlsafe(32)
        _desktop.tickets[key] = now + 60
        return key


def consume_ticket(key: str) -> bool:
    with _lock:
        if not key or _desktop is None or not _desktop.waiting:
            return False
        return _desktop.tickets.pop(key, 0) > time.monotonic()


def _start(args: list[str], **kwargs):
    return subprocess.Popen(
        args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, start_new_session=True, **kwargs,
    )


def _stop(process) -> None:
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        process.wait(timeout=2)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=2)


def _wait_port(port: int, process) -> None:
    deadline = time.monotonic() + 6
    while time.monotonic() < deadline and process.poll() is None:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("抖音安全验证窗口没有启动，请稍后重试。")


@contextmanager
def publish_desktop(owner: str, thread_id: str):
    global _desktop
    current = _Desktop(owner, thread_id)
    with _lock:
        if _desktop is not None:
            raise RuntimeError("抖音发布窗口正在使用，请等待当前发布结束后再试。")
        _desktop = current
    processes = []
    try:
        reader, writer = os.pipe()
        try:
            processes.append(_start(
                ["Xvfb", "-displayfd", str(writer), "-screen", "0", "1360x960x24", "-nolisten", "tcp"],
                pass_fds=(writer,),
            ))
            os.close(writer)
            writer = None
            if not select.select([reader], [], [], 6)[0]:
                raise RuntimeError("抖音安全验证窗口没有启动，请稍后重试。")
            number = os.read(reader, 32).decode("ascii").strip()
            if not number.isdigit():
                raise RuntimeError("抖音安全验证窗口没有启动，请稍后重试。")
            display = f":{number}"
        finally:
            os.close(reader)
            if writer is not None:
                os.close(writer)
        processes.append(_start([
            "x11vnc", "-display", display, "-nopw", "-forever", "-shared",
            "-noxdamage", "-listen", "127.0.0.1", "-rfbport", "5901",
        ]))
        _wait_port(5901, processes[-1])
        processes.append(_start(["websockify", "6081", "127.0.0.1:5901"]))
        _wait_port(6081, processes[-1])
        yield display, current.request_verification
    finally:
        with _lock:
            current.waiting = False
            current.tickets.clear()
        try:
            for process in reversed(processes):
                _stop(process)
        finally:
            with _lock:
                _desktop = None
