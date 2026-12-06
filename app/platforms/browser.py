"""用已登录的创作者会话发布图文，并读取页面自己返回的数据。

发布页面入口参考 social-auto-upload（MIT, Copyright (c) 2023 dreammis）。
"""
import base64
import json
import re
import time
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from app.platforms.normalize import harvest_contents, harvest_fans
from app.platforms.runtime import _in_container, account_dir, read_status, run_browser, write_status
from app.services.publish_prepare import markdown_to_html

_XHS_PUBLISH = "https://creator.xiaohongshu.com/publish/publish?from=homepage&target=image"
_XHS_NOTES = "https://creator.xiaohongshu.com/new/note-manager"
_DOUYIN_UPLOAD = "https://creator.douyin.com/creator-micro/content/upload"
_DOUYIN_MANAGE = "https://creator.douyin.com/creator-micro/content/manage"
_WECHAT_HOME = "https://mp.weixin.qq.com/"


def _wait_visible(page, selectors: tuple[str, ...], timeout_ms: int = 30000):
    """按顺序找第一个真正可见的元素。

    公众号编辑器里同时存在隐藏的 textarea#title 和可见的标题 ProseMirror，
    把两者写进一个逗号选择器再 .first，会抽到隐藏节点，点击必然超时。
    """
    deadline = time.time() + max(1, timeout_ms) / 1000
    while time.time() < deadline:
        for selector in selectors:
            locator = page.locator(selector).first
            try:
                if locator.count() and locator.is_visible():
                    return locator
            except Exception:
                continue
        page.wait_for_timeout(400)
    return None


def _shot(page, path: Path, selectors: tuple[str, ...]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    for selector in selectors:
        locator = page.locator(selector).first
        try:
            if locator.count() and locator.is_visible():
                locator.screenshot(path=str(path))
                return
        except Exception:
            continue
    page.screenshot(path=str(path))


_MARK_QR = """
() => {
  document.querySelectorAll('[data-real-qr]').forEach((node) => node.removeAttribute('data-real-qr'))
  const scoped = document.querySelector('#douyin_login_comp_scan_code_qrcode img, img.login__type__container__scan__qrcode')
  const images = scoped ? [scoped] : [...document.querySelectorAll('img')]
  const qr = images.find((node) => {
    const box = node.getBoundingClientRect()
    if (box.width < 100 || box.height < 100 || Math.abs(box.width - box.height) > 40) return false
    if (scoped) return true
    const src = node.currentSrc || node.src || ''
    return src.startsWith('data:image') || src.includes('scanlogin') || src.includes('qrcode')
  })
  if (!qr) return false
  qr.setAttribute('data-real-qr', '1')
  return true
}
"""

_XHS_QR_POINT = """
() => {
  const corner = [...document.querySelectorAll('img')].find((node) => {
    const box = node.getBoundingClientRect()
    return box.width >= 40 && box.width <= 90 && Math.abs(box.width - box.height) < 8 && box.x > window.innerWidth * 0.55
  })
  if (!corner) return null
  const box = corner.getBoundingClientRect()
  return {x: box.x + box.width / 2, y: box.y + box.height / 2}
}
"""


_EXPORT_QR = """
async () => {
  const img = document.querySelector("[data-real-qr='1']");
  if (!img) return null;
  const src = img.currentSrc || img.src || "";
  if (!src) return null;
  const probe = new Image();
  probe.src = src;
  try {
    await probe.decode();
  } catch (err) {
    return null;
  }
  const w = probe.naturalWidth;
  const h = probe.naturalHeight;
  if (!w || !h || w < 80 || h < 80) return null;
  const side = Math.max(w, h);
  const scale = Math.max(1, Math.round(600 / side));
  const pad = Math.round(side * 0.09) * scale;
  const canvas = document.createElement("canvas");
  canvas.width = w * scale + pad * 2;
  canvas.height = h * scale + pad * 2;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(probe, pad, pad, w * scale, h * scale);
  try {
    return canvas.toDataURL("image/png");
  } catch (err) {
    return null;
  }
}
"""


def _save_real_qr(page, path: Path) -> bool:
    """只保存页面上真正的登录二维码，不保存标志或整页。

    页面上那个 img 只有一百多像素、还贴着边，前端再缩到 150px 显示时模块
    会被插值糊掉，手机端扫不出来（表现为"扫了没反应"）。这里取原始 src
    放大若干倍并补足白边（静区），保证二维码在任何缩放下都清晰可扫。
    """
    try:
        if not page.evaluate(_MARK_QR):
            return False
    except Exception:
        return False

    try:
        payload = page.evaluate(_EXPORT_QR)
    except Exception:
        payload = None

    if isinstance(payload, str) and payload.startswith("data:image"):
        try:
            data = base64.b64decode(payload.split(",", 1)[1])
        except Exception:
            data = b""
        if len(data) > 800:
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.is_file() and path.read_bytes() == data:
                return True
            temporary = path.with_suffix(".tmp")
            temporary.write_bytes(data)
            temporary.replace(path)
            return True

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        page.locator("[data-real-qr='1']").first.screenshot(path=str(path))
    except Exception:
        return False
    return path.is_file() and path.stat().st_size > 800


def _open_login(page, platform: str, qr_path: Path) -> None:
    if platform == "xiaohongshu":
        page.goto("https://creator.xiaohongshu.com/login", wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(1500)
        point = page.evaluate(_XHS_QR_POINT)
        if point:
            page.mouse.click(point["x"], point["y"])
    elif platform == "douyin":
        # 抖音登录页要跑完安全校验才渲染二维码（约 20 秒），不必等 domcontentloaded，
        # 提交导航后直接盯二维码元素，能省掉几秒白等。
        page.goto("https://creator.douyin.com/", wait_until="commit", timeout=45000)
    else:
        page.goto(_WECHAT_HOME, wait_until="domcontentloaded", timeout=45000)
    for _ in range(120):
        if _save_real_qr(page, qr_path):
            return
        page.wait_for_timeout(250)
    raise RuntimeError("登录页没有出现二维码")


def _xhs_logged_in(page) -> bool:
    if "/login" in page.url:
        return False
    box = page.locator(".login-box-container").first
    try:
        return not (box.count() and box.is_visible())
    except Exception:
        return "creator.xiaohongshu.com" in page.url


def _any_page(page, check) -> bool:
    """登录成功可能发生在同一标签页跳转，也可能弹了新标签页，两边都要看。"""
    try:
        pages = list(page.context.pages)
    except Exception:
        pages = [page]
    for item in pages:
        try:
            if check(item):
                return True
        except Exception:
            continue
    return False


def _douyin_logged_in(page) -> bool:
    return _any_page(page, lambda item: "creator.douyin.com/creator-micro" in item.url)


_DOUYIN_SESSION_COOKIES = ("sessionid", "sessionid_ss", "sid_tt", "sid_guard", "uid_tt")


def _douyin_has_session(page) -> bool:
    """扫码确认后先落 cookie，URL 不一定会马上跳，cookie 才是可靠信号。"""
    try:
        cookies = page.context.cookies()
    except Exception:
        return False
    names = {item.get("name") for item in cookies}
    return bool(names.intersection(_DOUYIN_SESSION_COOKIES))


_DOUYIN_SCANNED = r"""
() => {
  const text = (document.body && document.body.innerText) || "";
  return /扫描成功|扫码成功|已扫码|已扫描|需在手机上|请在手机[\s\S]{0,6}确认|手机上确认|请确认登录/.test(text);
}
"""


def _enter_creator(page) -> bool:
    """确认登录后主动进创作者中心，顺带把会话坐实。"""
    try:
        page.goto("https://creator.douyin.com/creator-micro/home", wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(1200)
    except Exception:
        pass
    return "creator.douyin.com/creator-micro" in page.url


def _wechat_logged_in(page) -> bool:
    return _any_page(page, lambda item: "token=" in item.url or "/cgi-bin/home" in item.url)


def _listen(page) -> list:
    captured = []

    def remember(response) -> None:
        content_type = (response.headers or {}).get("content-type", "")
        if "json" not in content_type:
            return
        try:
            captured.append(response.json())
        except Exception:
            return

    page.on("response", remember)
    return captured


_IMAGE_INPUT = (
    'input[type="file"][accept*="image"], '
    'input[type="file"][accept*=".jpg"], '
    'input[type="file"][accept*=".png"], '
    'input[type="file"][accept*="jpeg"]'
)


def _upload_images(page, images: list[str], selector: str = _IMAGE_INPUT) -> None:
    try:
        page.locator(selector).first.set_input_files(images, timeout=10000)
    except Exception as exc:
        raise RuntimeError("没有找到图片上传框") from exc


def _wait_for_image_upload_input(page, timeout_ms: int = 30000):
    """抖音先渲染视频 file input，切换图文后才异步挂载图片 input。"""
    deadline = time.time() + max(1, timeout_ms) / 1000
    inputs = page.locator('input[type="file"]')
    while time.time() < deadline:
        try:
            for index in range(inputs.count()):
                item = inputs.nth(index)
                accept = (item.get_attribute("accept") or "").lower()
                if "image" not in accept:
                    continue
                if item.is_visible():
                    return item
        except Exception:
            pass
        page.wait_for_timeout(250)
    return None


def _wait_for_douyin_title_input(page, timeout_ms: int = 30000):
    """图文页标题控件的文案是“添加作品标题”，不是旧版“填写作品标题”。"""
    deadline = time.time() + max(1, timeout_ms) / 1000
    locator = page.locator('input[placeholder*="作品标题"], input[placeholder*="填写作品标题"], input[placeholder*="标题"]')
    while time.time() < deadline:
        try:
            for index in range(locator.count()):
                item = locator.nth(index)
                if item.is_visible() and item.is_editable():
                    return item
        except Exception:
            pass
        page.wait_for_timeout(250)
    return None


def _wait_for_douyin_editor(page, timeout_ms: int = 30000):
    deadline = time.time() + max(1, timeout_ms) / 1000
    locator = page.locator(
        "div.zone-container[contenteditable='true'], "
        "[contenteditable='true'][data-placeholder*='作品描述'], "
        "[contenteditable='true'][data-placeholder*='描述']"
    )
    while time.time() < deadline:
        try:
            for index in range(locator.count()):
                item = locator.nth(index)
                if item.is_visible() and item.is_editable():
                    return item
        except Exception:
            pass
        page.wait_for_timeout(250)
    return None


def _goto(page, url: str) -> None:
    page.goto(url, wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(2500)


def _walk_dom(root: dict) -> list[dict]:
    """把 DOM 快照摊平，包含闭合 shadow root 里的节点。"""
    nodes: list[dict] = []
    stack = [root]
    while stack:
        node = stack.pop()
        nodes.append(node)
        stack.extend(node.get("children") or [])
        stack.extend(node.get("shadowRoots") or [])
        if node.get("contentDocument"):
            stack.append(node["contentDocument"])
    return nodes


def _node_text(node: dict) -> str:
    parts: list[str] = []
    stack = [node]
    while stack:
        item = stack.pop()
        if item.get("nodeType") == 3:
            parts.append(item.get("nodeValue") or "")
            continue
        stack.extend(item.get("children") or [])
    return "".join(parts).strip()


def _scan_shadow_button(session, labels: tuple[str, ...]) -> dict | None:
    try:
        root = session.send("DOM.getDocument", {"depth": -1, "pierce": True})["root"]
    except Exception:
        return None
    for node in _walk_dom(root):
        if node.get("nodeType") != 1 or node.get("nodeName") != "BUTTON":
            continue
        if _node_text(node) not in labels:
            continue
        attrs = dict(zip((node.get("attributes") or [])[0::2], (node.get("attributes") or [])[1::2]))
        try:
            quad = session.send("DOM.getBoxModel", {"nodeId": node["nodeId"]})["model"]["content"]
        except Exception:
            continue
        xs, ys = quad[0::2], quad[1::2]
        return {
            "x": (min(xs) + max(xs)) / 2,
            "y": (min(ys) + max(ys)) / 2,
            "disabled": (attrs.get("aria-disabled") or "").lower() == "true"
            or "disabled" in attrs,
            "busy": (attrs.get("aria-busy") or "").lower() == "true",
        }
    return None


def _find_shadow_button(page, labels: tuple[str, ...], timeout_ms: int = 30000) -> dict | None:
    """小红书把发布按钮放在闭合 shadow DOM 里，定位器拿不到，只能走 CDP 取坐标。"""
    try:
        session = page.context.new_cdp_session(page)
    except Exception:
        return None
    deadline = time.time() + max(1, timeout_ms) / 1000
    seen = None
    try:
        while time.time() < deadline:
            found = _scan_shadow_button(session, labels)
            if found and not found["disabled"]:
                return found
            if found:
                seen = found
            page.wait_for_timeout(400)
    finally:
        try:
            session.detach()
        except Exception:
            pass
    return seen


def _over_body_limit(page) -> bool:
    """正文超字数时平台会提示「正文最多支持1000字」，点发布不会生效。"""
    try:
        body = page.inner_text("body")
    except Exception:
        return False
    if "最多支持1000字" in body or "正文超出" in body:
        return True
    for match in re.finditer(r"(\d{2,5})\s*/\s*1000", body):
        if int(match.group(1)) >= 1000:
            return True
    return False


def _fit_body(page, editor, note: str) -> str:
    """超字数就按比例往回缩，直到平台不再提示。"""
    current = note
    for _ in range(6):
        if not _over_body_limit(page):
            return current
        current = current[: max(200, int(len(current) * 0.85))]
        editor.fill(current)
        page.wait_for_timeout(700)
    return current


def _dismiss_tip(page) -> None:
    """「图片可以编辑啦」这类浮层会挡住点击，先点掉。"""
    for text in ("我知道了", "知道了"):
        tip = page.get_by_text(text, exact=True)
        try:
            if tip.count() and tip.first.is_visible():
                tip.first.click(timeout=3000)
                page.wait_for_timeout(400)
                return
        except Exception:
            continue


def _wait_published(page, timeout_ms: int = 15000) -> tuple[bool, str]:
    """点完发布后看页面有没有给确认。URL 变得快，文案隔一会儿再看，省时间。"""
    deadline = time.time() + timeout_ms / 1000
    hint = ""
    tick = 0
    while time.time() < deadline:
        url = page.url
        if "publish/success" in url or "published=true" in url or "note-manager" in url:
            return True, ""
        if tick % 4 == 0:
            try:
                body = page.inner_text("body")
            except Exception:
                body = ""
            if "发布成功" in body or "发布完成" in body or "提交成功" in body:
                return True, ""
            for word in ("发布失败", "上传失败", "请上传", "内容违规", "图片处理"):
                if word in body:
                    hint = word
                    break
        tick += 1
        page.wait_for_timeout(250)
    return False, hint


def _submit_publish(page, labels: tuple[str, ...] = ("发布",), attempts: int = 3) -> tuple[bool, str]:
    """点发布；没反应就再点一次。平台在提交中会把按钮置 busy，这时改成继续等。"""
    for index in range(attempts):
        found = _find_shadow_button(page, labels, 45000 if index == 0 else 8000)
        if not found:
            return False, "发布页上没有找到可点的发布按钮"
        if found["disabled"]:
            return False, "发布按钮一直是灰的，图片可能还在处理"
        page.mouse.move(found["x"], found["y"])
        page.wait_for_timeout(200)
        page.mouse.click(found["x"], found["y"])
        if _wait_published(page, 8000)[0]:
            return True, ""
        again = _find_shadow_button(page, labels, 1500)
        if again and again.get("busy"):
            if _wait_published(page, 60000)[0]:
                return True, ""
            return False, "平台一直在处理，没有返回结果"
    return False, f"点了 {attempts} 次发布都没有反应，图片可能还没处理完"


def _submit_douyin_note(page, title: str, timeout_ms: int = 90000, *, verification=None) -> dict:
    from playwright.sync_api import Error as PlaywrightError

    button = page.get_by_role("button", name="发布", exact=True).filter(visible=True)
    try:
        # 等待按钮进视口、可用并且没有被浮层遮挡。trial 本身不会点击。
        button.click(trial=True, timeout=30000)
    except PlaywrightError:
        return {
            "publish_status": "failed",
            "publish_error": "抖音编辑页的发布按钮不可操作，本次没有点击发布。请检查图片处理或页面提示后再试。",
        }

    waiting_sms = False
    try:
        button.click(timeout=8000, no_wait_after=True)
        deadline = time.monotonic() + timeout_ms / 1000
        while time.monotonic() < deadline:
            if not _douyin_logged_in(page):
                break
            sms_visible = page.get_by_text(
                "为确保是本人操作抖音账号", exact=False,
            ).filter(visible=True).first.is_visible()
            if sms_visible and not waiting_sms:
                if verification is None:
                    return {
                        "publish_status": "unknown", "publish_error": "",
                        "detail": "抖音要求本人完成短信验证，发布尚未确认。",
                    }
                waiting_sms = True
                verification(True)
                deadline = time.monotonic() + 300
            elif waiting_sms and not sms_visible:
                waiting_sms = False
                verification(False)
                deadline = time.monotonic() + timeout_ms / 1000
            if waiting_sms:
                page.wait_for_timeout(500)
                continue
            for label in ("发布成功", "提交成功", "发布完成", "已提交审核"):
                if page.get_by_text(label, exact=True).filter(visible=True).first.is_visible():
                    return {"publish_status": "published", "publish_error": "", "detail": f"抖音返回：{label}"}
            for label in ("发布失败", "上传失败", "请上传图片"):
                if page.get_by_text(label, exact=True).filter(visible=True).first.is_visible():
                    return {"publish_status": "failed", "publish_error": f"抖音提示：{label}"}
            if urlsplit(page.url).path.rstrip("/") == urlsplit(_DOUYIN_MANAGE).path:
                if page.get_by_text(title, exact=True).filter(visible=True).first.is_visible():
                    return {"publish_status": "published", "publish_error": "", "detail": "在抖音作品管理中看到了提交的标题"}
            page.wait_for_timeout(400)
    except PlaywrightError:
        # 点击后页面或连接中断，无法判断请求是否已发出，更不能自动补点。
        pass
    return {
        "publish_status": "unknown",
        "publish_error": "",
        "detail": (
            "抖音短信验证未在窗口关闭前完成，本次发布没有得到确认。"
            if waiting_sms else "抖音没有返回可确认的结果。请到作品管理核对同名作品，包括审核中的作品。"
        ),
    }


def publish_note(page, platform: str, title: str, note: str, tags: list[str], images: list[str], *, verification=None) -> dict:
    if platform == "xiaohongshu":
        _goto(page, _XHS_PUBLISH)
        if not _xhs_logged_in(page):
            raise RuntimeError("小红书还没有登录")
        _upload_images(page, images)
        title_box = page.locator('input[placeholder*="填写标题"]').first
        title_box.wait_for(state="visible", timeout=30000)
        title_box.fill(title)
        editor = page.locator('div.ProseMirror[contenteditable="true"], p[data-placeholder*="输入正文描述"]').first
        editor.click()
        editor.fill(note)
        note = _fit_body(page, editor, note)
        for tag in tags:
            editor.type(f"#{tag}")
            page.keyboard.press("Enter")
        _dismiss_tip(page)
        page.keyboard.press("Escape")
        page.wait_for_timeout(300)
        done, reason = _submit_publish(page, ("发布",))
        if done:
            return {"publish_status": "published", "publish_error": "", "detail": "已从小红书创作者后台提交"}
        detail = "已经点了发布，但平台没有返回确认页，请到后台核对"
        if reason:
            detail = f"{detail}（{reason}）"
        return {"publish_status": "unknown", "publish_error": "", "detail": detail}
    if platform == "douyin":
        _goto(page, _DOUYIN_UPLOAD)
        if not _douyin_logged_in(page):
            raise RuntimeError("抖音还没有登录")
        page.get_by_text("发布图文", exact=True).click()
        image_input = _wait_for_image_upload_input(page)
        if image_input is None:
            raise RuntimeError("抖音图文上传区没有加载图片选择框，请重新进入发布图文")
        try:
            image_input.set_input_files(images, timeout=30000)
        except Exception as exc:
            raise RuntimeError("抖音图片已选中，但上传控件没有接受图片") from exc
        page.wait_for_url("**/creator-micro/content/post/image**", timeout=90000)
        title_box = _wait_for_douyin_title_input(page)
        if title_box is None:
            raise RuntimeError("抖音图文编辑页没有加载作品标题输入框")
        title_box.fill(title)
        zone = _wait_for_douyin_editor(page)
        if zone is None:
            raise RuntimeError("抖音图文编辑页没有加载作品描述编辑框")
        zone.click()
        zone.fill(note)
        note = _fit_body(page, zone, note)
        for tag in tags:
            zone.type(f" #{tag}")
        _dismiss_tip(page)
        page.keyboard.press("Escape")
        return _submit_douyin_note(page, title, verification=verification)
    raise RuntimeError("这个平台不使用图文发布")


def _dismiss_wechat_notice(page) -> None:
    """公众号编辑器会叠好几层引导弹窗（合规提示、话题卡片、路线指南…）。

    这些弹窗盖住整页，点击全被拦掉，但 fill 不受影响，所以现象是内容填进去了、
    一点按钮就干等超时。这里循环点掉所有可见的「我知道了」。
    """
    for _ in range(4):
        clicked = False
        for label in ("我知道了", "知道了"):
            tips = page.get_by_text(label, exact=True)
            try:
                total = tips.count()
            except Exception:
                continue
            for index in range(total):
                item = tips.nth(index)
                try:
                    if not item.is_visible():
                        continue
                except Exception:
                    continue
                if _safe_click(item, 4000):
                    page.wait_for_timeout(600)
                    clicked = True
                break
            if clicked:
                break
        if not clicked:
            return


def _safe_click(locator, timeout_ms: int = 10000) -> bool:
    """正常点不到就绕过遮挡再点一次，公众号的浮层经常拦指针。"""
    try:
        locator.click(timeout=timeout_ms)
        return True
    except Exception:
        try:
            locator.click(timeout=3000, force=True)
            return True
        except Exception:
            return False


def _wechat_media_path(url: str) -> str:
    from urllib.parse import urlsplit

    parsed = urlsplit(url)
    if parsed.scheme not in {"https", "http", ""} or parsed.hostname != "mmbiz.qpic.cn":
        return ""
    # 微信可能对同一素材使用不同尺寸的地址，末尾的尺寸和参数不属于素材标识。
    media, _, size = parsed.path.rstrip("/").rpartition("/")
    return media if media.count("/") >= 2 and size.isascii() and size.isdigit() else parsed.path


def _wechat_fill_body(editor, body_html: str) -> None:
    # 让微信的编辑器处理富文本粘贴，使改动进入编辑器自己的文档状态。
    accepted = editor.evaluate(
        """(editor, html) => {
            const template = document.createElement('template');
            template.innerHTML = html;
            const text = template.content.textContent;
            if (!text.trim()) return false;
            editor.focus();
            const clipboard = new DataTransfer();
            clipboard.setData('text/html', html);
            clipboard.setData('text/plain', text);
            return !editor.dispatchEvent(new ClipboardEvent('paste', {
                clipboardData: clipboard, bubbles: true, cancelable: true,
            }));
        }""",
        body_html,
    )
    if not accepted or not editor.evaluate(
        r"""(editor, html) => {
            const template = document.createElement('template');
            template.innerHTML = html;
            const compactText = (node) => node.textContent.replace(/\s/g, '');
            const headingText = (root) => [...root.querySelectorAll('p')]
                .filter((paragraph) => [...paragraph.querySelectorAll('strong span')]
                    .some((span) => span.style.fontSize === '18px'))
                .map(compactText).join('\n');
            return compactText(editor) === compactText(template.content)
                && headingText(editor) === headingText(template.content);
        }""",
        body_html,
    ):
        raise RuntimeError("微信编辑器没有完整保留正文或小标题格式")


def _wechat_insert_body_image(page, editor, path: str) -> str:
    """只选一次本地文件；跟踪本次服务器上传和正文中新增的同一张图。"""
    from collections import Counter
    from urllib.parse import parse_qs, urlsplit

    def image_paths():
        sources = editor.locator("img").evaluate_all(
            "images => images.map(img => [img.getAttribute('data-src'), img.currentSrc, img.src])"
        )
        return Counter(
            key for image in sources
            for key in {_wechat_media_path(src or "") for src in image} if key
        )

    def is_upload_receipt(response):
        url = urlsplit(response.url)
        return (url.hostname == "mp.weixin.qq.com" and url.path == "/cgi-bin/filetransfer"
                and parse_qs(url.query).get("action") == ["upload_material"] and response.request.method == "POST")

    before = image_paths()
    editor.press("Control+End")
    editor.press("Enter")
    # 下拉菜单依赖鼠标悬停，文件控件已存在，可以直接交给微信编辑器处理。
    upload = page.locator('#js_editor_insertimage input[type="file"][name="file"]')
    upload.wait_for(state="attached", timeout=8000)
    with page.expect_response(is_upload_receipt, timeout=60000) as receipt:
        upload.set_input_files(path, timeout=8000)
    response = receipt.value
    payload = response.json()
    if not response.ok or (payload.get("base_resp") or {}).get("ret") != 0:
        raise RuntimeError("微信未接受正文图片上传")
    uploaded = _wechat_media_path(str(payload.get("cdn_url") or ""))
    if not uploaded:
        raise RuntimeError("微信未返回有效的正文图片地址")
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        if image_paths()[uploaded] > before[uploaded]:
            return uploaded
        page.wait_for_timeout(250)
    raise RuntimeError("微信已接收图片，但正文没有出现对应图片")


def _wechat_set_cover_from_body(page, cover_path: str) -> None:
    """用已上传的封面图；只读微信的真实回执，不改动页面字段。"""
    from urllib.parse import urlsplit

    page.get_by_text("拖拽或选择封面", exact=True).first.click(timeout=10000)
    page.locator(".js_selectCoverFromContent:visible").click(timeout=8000)
    dialogs = page.locator(".weui-desktop-dialog:visible")
    picker = dialogs.filter(has_text="请从正文插入的图片")
    items = picker.locator(".appmsg_content_img_item")
    items.first.wait_for(state="visible", timeout=15000)
    for item in items.all():
        background = item.locator(".appmsg_content_img").evaluate("n => getComputedStyle(n).backgroundImage")
        match = re.search(r'''url\(["']?([^"')]+)''', background)
        if match and _wechat_media_path(match[1]) == cover_path:
            # 选中状态由外层选项处理，缩略图本身可能被蒙层盖住。
            item.click(timeout=8000)
            break
    else:
        raise RuntimeError("微信的封面选图列表里没有本篇选定的图片")
    picker.get_by_role("button", name="下一步", exact=True).click(timeout=8000)
    crop = dialogs.filter(has_text="编辑封面")
    confirm = crop.get_by_role("button", name="确认", exact=True)
    confirm.wait_for(state="visible", timeout=30000)
    with page.expect_response(
        lambda r: urlsplit(r.url).hostname == "mp.weixin.qq.com"
        and urlsplit(r.url).path == "/cgi-bin/cropimage" and r.request.method == "POST"
        and "size_count=" in (r.request.post_data or ""), timeout=30000,
    ) as receipt:
        confirm.click(timeout=8000)
    response = receipt.value
    payload = response.json()
    crops = payload.get("result") or []
    if not (response.ok and (payload.get("base_resp") or {}).get("ret") == 0
            and any(x.get("file_id") and _wechat_media_path(x.get("cdnurl") or "") for x in crops)):
        raise RuntimeError("微信没有返回有效的封面图片")
    crop.wait_for(state="hidden", timeout=15000)
    # 占位文字一直留在预览图下，即使裁剪成功也可能被判为可见。
    page.locator("#js_cover_area .js_cover_preview_new:visible, .has_thumb .js_appmsg_thumb_new:visible").first.wait_for(
        state="visible", timeout=15000
    )


def _wechat_result(status, detail):
    return {"publish_status": status, "detail": detail, "publish_error": detail if status == "failed" else ""}


def _wechat_history_articles(page, title: str, *, previous: set[str] | None = None) -> set[str] | None:
    """只读取已发表的文章；读取失败与已读但无匹配分别处理。"""
    from urllib.parse import urlsplit

    try:
        if urlsplit(page.url).path != "/cgi-bin/appmsgpublish":
            if urlsplit(page.url).path != "/cgi-bin/home":
                _goto(page, _WECHAT_HOME)
            page.get_by_role("link", name="发表记录", exact=True).click(timeout=8000)
            page.wait_for_url("**/cgi-bin/appmsgpublish**", timeout=10000)
        rows = page.locator(".publish_hover_content:visible")
        empty = page.get_by_text(re.compile(r"^(暂无发表记录|暂无数据|暂无内容)$")).filter(visible=True)
        rows.or_(empty).first.wait_for(state="visible", timeout=8000)

        def public_links():
            links = rows.filter(has=page.get_by_text("已发表", exact=True)).locator(
                "a.weui-desktop-mass-appmsg__title[href]"
            ).filter(has=page.get_by_text(title, exact=True)).filter(visible=True)
            return {
                f"https://mp.weixin.qq.com{link.path}"
                for url in links.evaluate_all("links => links.map(a => a.href)")
                if (link := urlsplit(url)).scheme in {"https", "http"}
                and link.netloc == "mp.weixin.qq.com" and link.path.startswith("/s/")
            }

        found = public_links()
        if previous is not None and not found.difference(previous):
            # 发表记录可能比手机端的成功提示晚到，重新读取一次。
            page.reload(wait_until="domcontentloaded", timeout=10000)
            rows.or_(empty).first.wait_for(state="visible", timeout=8000)
            found = public_links()
        return found
    except Exception:
        return None


def _wechat_verify_new_article(page, title: str, previous: set[str] | None) -> dict | None:
    if not title or previous is None:
        return None
    links = _wechat_history_articles(page, title, previous=previous)
    new_links = (links or set()) - previous
    if len(new_links) == 1:
        return {**_wechat_result("published", "已在微信公众平台发表记录核实这篇文章"), "article_url": new_links.pop()}
    return None


def _wechat_unconfirmed(detail: str, history_before: set[str] | None) -> dict:
    result = _wechat_result("unknown", detail)
    if history_before is not None:
        result["history_before"] = sorted(history_before)
    return result


def _submit_wechat_article(page, qr_path: Path, timeout_ms: int = 30000, *, title: str = "", wait_seconds: int = 90, on_scan=None, history_before: set[str] | None = None) -> dict:
    from urllib.parse import urlsplit

    dialogs = page.locator(".weui-desktop-dialog:visible, [role=dialog]:visible")
    success = page.get_by_text(re.compile(r"^(发表成功|发布成功)[！!。]?$"), exact=True)
    failures = ("必须插入一张封面图片", "必须插入一张图片", "标题不能为空", "正文不能为空", "发表失败")
    verification = page.locator('.qrcode_scan img.js_qrcode[src*="/safe/safeqrcode"]:visible')
    page.get_by_role("button", name="发表", exact=True).click(timeout=10000)
    deadline = time.monotonic() + timeout_ms / 1000
    sent = declared = continued = False
    qr_saved = False
    while time.monotonic() < deadline:
        if (sent or continued or qr_saved) and urlsplit(page.url).path == "/cgi-bin/home":
            break
        for error in failures:
            if page.get_by_text(error, exact=True).locator("visible=true").count():
                return _wechat_result("failed", error)
        if success.locator("visible=true").count():
            return _wechat_result("published", "微信页面已确认发表成功")
        if not qr_saved:
            qr = verification.or_(dialogs.filter(has_text=re.compile("扫码|扫描二维码")).locator(
                "img[class*=qrcode]:visible, [class*=qrcode] img:visible, canvas:visible"
            ))
            if qr.count():
                qr.first.screenshot(path=str(qr_path))
                qr_saved = True
                if on_scan is not None:
                    on_scan()
                deadline = time.monotonic() + wait_seconds
        if qr_saved:
            # 保持当前微信编辑器运行，才能收到手机端的验证结果。
            page.wait_for_timeout(350)
            continue
        source = dialogs.filter(has_text="创作来源")
        if source.count() and not declared:
            source.get_by_text("内容由AI生成", exact=True).click(timeout=8000)
            source.get_by_role("button", name="确认", exact=True).click(timeout=8000)
            declared = True
        proceed = dialogs.get_by_role("button", name="继续发表", exact=True)
        if not continued and proceed.count() == 1:
            # 微信有时会在正式提交前再确认一次；避免在回执延迟时重复点击。
            continued = True
            proceed.click(timeout=8000)
            continue
        final = dialogs.filter(has_text="群发通知")
        if final.count() and not sent:
            # 最终提交只能尝试一次，响应丢失时由发表记录核对。
            sent = True
            try:
                final.get_by_role("button", name="发表", exact=True).click(timeout=8000)
            except Exception:
                break
        page.wait_for_timeout(350)
    if sent or continued or qr_saved:
        verified = _wechat_verify_new_article(page, title, history_before)
        if verified:
            return verified
    if qr_saved:
        return _wechat_unconfirmed("未在扫码窗口内收到微信发表回执，请到公众号发表记录核对。", history_before)
    detail = "微信没有返回发表成功回执，请在发表记录中核对这篇标题"
    return _wechat_unconfirmed(detail, history_before if sent or continued else None)


def publish_wechat_article(page, title: str, digest: str, body: str, cover: str | None, qr_path: Path, wait_seconds: int, images: list[str] | None = None, *, on_scan=None) -> dict:
    from urllib.parse import parse_qs, urlencode, urlsplit

    paths = list(images or ([cover] if cover else []))
    body_html = markdown_to_html(body, title)
    if not paths or not body_html.strip() or not title.strip():
        raise RuntimeError("微信公众号发表需要标题、正文和图片")
    phase = "连接微信公众平台"
    try:
        _goto(page, _WECHAT_HOME)
        token = parse_qs(urlsplit(page.url).query).get("token", [""])[0]
        if not token:
            raise RuntimeError("微信公众号还没有登录，请在账号设置中重新扫码")
        # 先记录已发表的同名文章，以免扫完码后误把旧文章认成本次结果。
        history_before = _wechat_history_articles(page, title) if on_scan is not None else None
        phase = "打开微信文章编辑器"
        query = urlencode(dict(t="media/appmsg_edit_v2", action="edit", isNew=1, type=77,
                               createType=0, token=token, lang="zh_CN"))
        _goto(page, _WECHAT_HOME + "cgi-bin/appmsg?" + query)
        _dismiss_wechat_notice(page)
        phase = "填写文章标题、正文"
        page.locator(".title-editor__input .ProseMirror:visible, #title:visible").first.fill(title)
        # #js_editor 还包含标题等编辑区，不能用它来定位正文里的图片。
        prose = page.locator("#ueditor_0 .ProseMirror:visible, #ueditor_0[contenteditable=true]:visible").first
        _wechat_fill_body(prose, body_html)
        uploaded = {}
        for index, path in enumerate(paths, 1):
            phase = f"上传正文第 {index}/{len(paths)} 张图"
            uploaded[path] = _wechat_insert_body_image(page, prose, path)
        phase = "将已上传的图片设为微信必填封面"
        _wechat_set_cover_from_body(page, uploaded[cover or paths[0]])
    except Exception as exc:
        detail = str(exc) if isinstance(exc, RuntimeError) else "微信页面未完成这一步"
        raise RuntimeError(f"{phase}失败：{detail}") from exc
    try:
        return _submit_wechat_article(
            page, qr_path, title=title, wait_seconds=wait_seconds, on_scan=on_scan, history_before=history_before,
        )
    except Exception:
        return _wechat_verify_new_article(page, title, history_before) or _wechat_result(
            "unknown", "已进入微信发表流程，但回执中断，请核对发表记录",
        )


def logged_in(page, platform: str) -> bool:
    if platform == "xiaohongshu":
        _goto(page, "https://creator.xiaohongshu.com/new/home")
        return _xhs_logged_in(page)
    if platform == "douyin":
        _goto(page, _DOUYIN_MANAGE)
        return _douyin_logged_in(page)
    _goto(page, _WECHAT_HOME)
    return _wechat_logged_in(page)


def _collect_settle(page, captured: list, platform: str, today: str, seconds: float = 12.0) -> None:
    """列表接口经常比 domcontentloaded 晚回来，等它带内容再解析，别抓到空就跑。"""
    deadline = time.time() + seconds
    while time.time() < deadline:
        for payload in captured:
            if harvest_contents(platform, payload, today):
                page.wait_for_timeout(600)
                return
        page.wait_for_timeout(400)


def collect_platform(page, platform: str) -> dict:
    captured = _listen(page)
    today = date.today().isoformat()
    if platform == "xiaohongshu":
        _goto(page, _XHS_NOTES)
        if not _xhs_logged_in(page):
            raise RuntimeError("小红书还没有登录")
    elif platform == "douyin":
        _goto(page, _DOUYIN_MANAGE)
        if not _douyin_logged_in(page):
            raise RuntimeError("抖音还没有登录")
        _goto(page, "https://creator.douyin.com/creator-micro/data-center/operation")
    else:
        _goto(page, _WECHAT_HOME)
        if not _wechat_logged_in(page):
            raise RuntimeError("微信公众号还没有登录")
    _collect_settle(page, captured, platform, today)
    contents = []
    fans = 0
    for payload in captured:
        contents.extend(harvest_contents(platform, payload, today))
        fans = max(fans, harvest_fans(payload))
    unique = {}
    for item in contents:
        unique[(item["platform"], item["title"])] = item
    rows = list(unique.values())
    return {
        "fans": fans,
        "contents": rows,
        "reads": sum(item["views"] for item in rows),
        "likes": sum(item["likes"] for item in rows),
        "comments": sum(item["comments"] for item in rows),
    }


def _append_trace(path: Path, entry: dict, limit: int = 120) -> None:
    """登录过程留痕，方便回看手机确认到底有没有回传到浏览器。"""
    try:
        items = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []
        if not isinstance(items, list):
            items = []
    except Exception:
        items = []
    items.append(entry)
    try:
        path.write_text(json.dumps(items[-limit:], ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


_TRACE_SECRET_KEYS = ("token", "ticket", "cookie", "password", "secret", "qrcode", "captcha", "authorization")


def _trace_safe_value(value, key: str = ""):
    if any(part in key.lower() for part in _TRACE_SECRET_KEYS):
        return "[redacted]"
    if isinstance(value, dict):
        return {name: _trace_safe_value(item, str(name)) for name, item in value.items()}
    if isinstance(value, list):
        return [_trace_safe_value(item) for item in value]
    if isinstance(value, str):
        stripped = value.strip()
        if stripped.startswith(("{", "[")):
            try:
                return _trace_safe_value(json.loads(stripped), key)
            except json.JSONDecodeError:
                pass
        return value[:240]
    return value


def _trace_safe_body(body: str) -> str:
    try:
        payload = json.loads(body)
    except (TypeError, json.JSONDecodeError):
        safe = re.sub(
            r'(?i)(qrcode|token|ticket|cookie|captcha|authorization)(["=:\s]+)([^&,}\s"]+)',
            r'\1\2[redacted]',
            body,
        )
        return safe[:1200]
    return json.dumps(_trace_safe_value(payload), ensure_ascii=False)[:1200]


def _trace_response(response, path: Path, started: float) -> str:
    """记录扫码/确认相关请求，返回响应体供上层判断登录进展。"""
    try:
        url = response.url
        if not any(key in url for key in ("qrcode", "scan", "check_qr")):
            return ""
        body = ""
        try:
            body = response.text()
        except Exception:
            body = ""
        _append_trace(path, {
            "t": round(time.time() - started, 1),
            "status": response.status,
            "url": url.split("?", 1)[0][:150],
            "body": _trace_safe_body(body),
        })
        return body
    except Exception:
        return ""


_SCAN_RANK = {
    "请用手机扫码": 0,
    "已扫码，请在手机上点确认登录": 1,
    "抖音要求安全验证，请在手机上完成验证": 2,
    "已扫码；抖音要求在 App 内完成账号安全验证": 2,
    "已确认登录，正在进入创作者中心": 3,
}


def _scan_hint(body: str) -> str:
    if not body:
        return ""
    try:
        payload = json.loads(body)
    except (TypeError, json.JSONDecodeError):
        payload = {}
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        data = payload if isinstance(payload, dict) else {}

    account_flow = str(data.get("account_flow") or "").lower()
    captcha = data.get("captcha")
    description = str(data.get("description") or data.get("message") or "")
    status = str(data.get("status") or "").lower()
    if account_flow == "verify" or captcha or "安全验证" in description:
        return "已扫码；抖音要求在 App 内完成账号安全验证"
    if status in {"confirmed", "success", "authorized", "completed", "complete"} or data.get("is_confirmed") is True:
        return "已确认登录，正在进入创作者中心"

    scan_app_id = data.get("scan_app_id")
    scanned = str(scan_app_id or "").strip() not in {"", "0", "None"}
    if scanned or status in {"scan", "scanned", "scan_success", "waiting_confirm", "waiting_confirmation"}:
        return "已扫码，请在手机上点确认登录"

    if any(phrase in description for phrase in ("已扫码", "扫描成功", "扫码成功", "请确认登录")):
        return "已扫码，请在手机上点确认登录"
    return ""


def _login_timeout_message(platform: str, scan_message: str) -> str:
    if platform != "douyin":
        return "二维码已过期，请重新连接"
    if "安全验证" in scan_message:
        return "已扫码，但抖音要求在 App 内完成账号安全验证；验证通过后请重新扫码连接"
    if "已扫码" in scan_message or "已确认" in scan_message:
        return "已收到扫码，但抖音未完成登录授权；请检查 App 登录验证提示后重新扫码"
    return "抖音未收到扫码，二维码已过期，请重新扫码"


_TRACE_PAGE = r"""
() => {
  const text = (document.body && document.body.innerText || "").replace(/\s+/g, " ");
  return text.slice(0, 200);
}
"""


def _trace_page(page, path: Path, started: float) -> None:
    try:
        names = sorted({item.get("name") for item in page.context.cookies("https://creator.douyin.com")})
        _append_trace(path, {
            "t": round(time.time() - started, 1),
            "kind": "page",
            "url": page.url[:120],
            "text": page.evaluate(_TRACE_PAGE),
            "cookies": names[:40],
        })
    except Exception:
        pass


def login_and_wait(
    user_id: str,
    platform: str,
    wait_seconds: int = 300,
    interactive_browser: bool = False,
) -> None:
    from app.core.logger import app_logger

    folder = account_dir(user_id, platform)
    profile = folder / "profile"
    qr_path = folder / "qr.png"
    if qr_path.is_file():
        qr_path.unlink()
    trace_file = folder / "login_trace.json"
    if trace_file.is_file():
        trace_file.unlink()
    opening_message = "正在启动独立登录浏览器" if interactive_browser else "正在打开登录页（约 15 秒）"
    write_status(user_id, platform, "waiting_scan", opening_message)
    started = time.time()

    def worker(page):
        trace_path = folder / "login_trace.json"
        state = {"message": "请在独立登录窗口中扫码并确认" if interactive_browser else "请用手机扫码"}

        def say(message: str) -> None:
            """只允许状态往更靠后的阶段推进，避免页面文案把安全验证提示盖掉。"""
            if _SCAN_RANK.get(message, 0) <= _SCAN_RANK.get(state["message"], 0):
                return
            state["message"] = message
            try:
                write_status(user_id, platform, "waiting_scan", message)
                app_logger.info(f"platform_scan_state platform={platform} state={message}")
            except Exception:
                pass

        def on_response(response) -> None:
            hint = _scan_hint(_trace_response(response, trace_path, started))
            if not hint:
                return
            say(hint)
            if hint.startswith("抖音要求安全验证"):
                try:
                    # 把验证页截下来，方便判断是短信、滑块还是别的验证方式
                    page.screenshot(path=str(folder / "verify.png"))
                except Exception:
                    pass

        try:
            page.on("response", on_response)
        except Exception:
            pass
        _open_login(page, platform, qr_path)
        app_logger.info(f"platform_qr_ready platform={platform} seconds={time.time() - started:.1f}")
        write_status(user_id, platform, "waiting_scan", state["message"])
        elapsed = 0
        while elapsed < wait_seconds:
            page.wait_for_timeout(1000)
            elapsed += 1
            if elapsed % 60 == 0:
                write_status(user_id, platform, "waiting_scan", state["message"])
            if elapsed % 3 == 0:
                _trace_page(page, trace_path, started)
            if platform == "xiaohongshu" and _xhs_logged_in(page):
                return True
            if platform == "douyin":
                if _douyin_logged_in(page):
                    app_logger.info(f"platform_login_url platform={platform} seconds={time.time() - started:.1f}")
                    return True
                # 手机点了确认后有时只落 cookie、不主动跳转，这里补一次跳转验证
                if _douyin_has_session(page) and _enter_creator(page):
                    app_logger.info(f"platform_login_cookie platform={platform} seconds={time.time() - started:.1f}")
                    return True
                try:
                    if page.evaluate(_DOUYIN_SCANNED):
                        say("已扫码，请在手机上点确认登录")
                except Exception:
                    pass
            if platform == "wechat" and _wechat_logged_in(page):
                return True
            _save_real_qr(page, qr_path)
        if platform == "douyin" and _douyin_has_session(page) and _enter_creator(page):
            return True
        return False

    try:
        connected = run_browser(profile, worker, headless=not interactive_browser)
    except Exception as exc:
        app_logger.warning(f"platform_login_error platform={platform} error={str(exc)[:180]}")
        write_status(user_id, platform, "error", str(exc)[:180])
        return
    if connected:
        app_logger.info(f"platform_login_ok platform={platform} seconds={time.time() - started:.1f}")
        write_status(user_id, platform, "connected", "已登录")
    else:
        app_logger.warning(f"platform_login_timeout platform={platform} seconds={time.time() - started:.1f}")
        message = _login_timeout_message(platform, state["message"])
        write_status(user_id, platform, "expired", message)


def ensure_connected(user_id: str, platform: str) -> None:
    if read_status(user_id, platform)["state"] != "connected":
        raise RuntimeError(f"{platform}还没有登录")


def run_publish(user_id: str, platform: str, title: str, note: str, tags: list[str], images: list[str], digest: str = "", cover: str | None = None, qr_wait: int = 90, *, thread_id: str = "", on_wechat_scan=None) -> dict:
    folder = account_dir(user_id, platform)
    ensure_connected(user_id, platform)

    def worker(page):
        if platform == "wechat":
            connection = read_status(user_id, platform)["updated_at"]
            result = publish_wechat_article(page, title, digest or note[:120], note, cover, folder / "publish_qr.png", qr_wait, images, on_scan=on_wechat_scan)
            if "history_before" in result:
                result["connection"] = connection
            return result
        return publish_note(page, platform, title, note, tags, images)

    try:
        if platform == "douyin" and thread_id and _in_container():
            from app.platforms.publish_desktop import publish_desktop

            with publish_desktop(user_id, thread_id) as (display, verification):
                return run_browser(
                    folder / "profile",
                    lambda page: publish_note(page, platform, title, note, tags, images, verification=verification),
                    headless=False, display=display,
                )
        return run_browser(folder / "profile", worker)
    except RuntimeError as exc:
        # 会话其实已经掉了就别再显示「已连接」，否则用户一直点发布也不知道要重连
        if "还没有登录" in str(exc) or "登录凭证" in str(exc):
            write_status(user_id, platform, "expired", "登录已失效，请重新连接")
        raise


def run_wechat_publish_check(user_id: str, title: str, previous: set[str], connection: str) -> dict | None:
    def same_connection():
        status = read_status(user_id, "wechat")
        return status["state"] == "connected" and status["updated_at"] == connection

    def worker(page):
        if not same_connection():
            return None
        return _wechat_verify_new_article(page, title, previous)

    if not same_connection():
        return None
    return run_browser(account_dir(user_id, "wechat") / "profile", worker)


def run_collect(user_id: str, platform: str) -> dict:
    ensure_connected(user_id, platform)
    return run_browser(account_dir(user_id, platform) / "profile", lambda page: collect_platform(page, platform))
