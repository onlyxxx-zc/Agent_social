import base64
import json
import os
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import parse_qs, urlsplit

import pytest

from app.platforms import browser


_EDITOR = """
<div id="js_editor">
  <div class="title-editor__input"><div class="ProseMirror" contenteditable></div></div>
  <div id="ueditor_0"><div class="ProseMirror" contenteditable></div></div>
</div>
<div id="js_editor_insertimage"><span>图片</span>
  <div hidden>本地上传 <input type="file" name="file"></div>
</div>
<div id="js_cover_area">
  <button id="pick">拖拽或选择封面</button>
  <button class="js_selectCoverFromContent" hidden>从正文选择</button>
  <img class="js_cover_preview_new" hidden>
</div>
<button id="publish">发表</button>
<section id="dialog" class="weui-desktop-dialog" hidden></section>
<output></output>
<script>
const editor = document.querySelector('#ueditor_0 .ProseMirror');
editor.addEventListener('paste', event => {
  event.preventDefault();
  if (window.dropPasteFormatting) {
    editor.textContent = event.clipboardData.getData('text/plain');
    return;
  }
  const template = document.createElement('template');
  template.innerHTML = event.clipboardData.getData('text/html');
  editor.replaceChildren(template.content);
});
const dialog = document.querySelector('#dialog');
let selected;
function show(html) { dialog.innerHTML = html; dialog.hidden = false; }
function post(url, body) {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open('POST', url);
    request.responseType = 'json';
    request.onload = () => resolve(request.response);
    request.onerror = reject;
    request.send(body);
  });
}
document.querySelector('[type=file]').onchange = async event => {
  const file = event.target.files[0];
  const img = document.createElement('img');
  img.dataset.src = URL.createObjectURL(file);
  editor.append(img, document.createElement('img')); // 微信的本地预览和空占位
  const {cdn_url} = await post('/cgi-bin/filetransfer?action=upload_material', file);
  if (cdn_url) img.src = cdn_url.replace('/0?', '/640?');
};
document.querySelector('#pick').onclick = () => {
  document.querySelector('.js_selectCoverFromContent').hidden = false;
};
document.querySelector('.js_selectCoverFromContent').onclick = () => {
  show('<p>请从正文插入的图片</p><button>下一步</button>');
  for (const img of editor.querySelectorAll('img[src]')) {
    const item = document.createElement('div');
    item.className = 'appmsg_content_img_item';
    const thumb = document.createElement('button');
    thumb.className = 'appmsg_content_img';
    thumb.style.backgroundImage = 'url(' + img.src.replace('/640?', '/300?') + ')';
    item.onclick = () => { selected = new URL(img.src).pathname.split('/')[2]; };
    item.append(thumb);
    dialog.prepend(item);
  }
  dialog.querySelector(':scope > button').onclick = () => {
    show('<p>编辑封面</p><button>确认</button>');
    dialog.querySelector('button').onclick = async () => {
      const {result} = await post('/cgi-bin/cropimage', new URLSearchParams({size_count: 1, selected}));
      if (!result) return;
      dialog.hidden = true;
      const preview = document.querySelector('.js_cover_preview_new');
      preview.src = result[0].cdnurl;
      preview.hidden = false;
    };
  };
};
document.querySelector('#publish').onclick = () => {
  document.querySelector('#publish').hidden = true;
  show('<p>发表</p><button>继续发表</button>');
  dialog.lastElementChild.onclick = () => {
    show('<p>创作来源</p><button>内容由AI生成</button><button>确认</button>');
    dialog.firstElementChild.nextElementSibling.onclick = () => { window.declared = true; };
    dialog.lastElementChild.onclick = () => {
      if (!window.declared) return;
      show('<p>群发通知</p><button>发表</button>');
      dialog.lastElementChild.onclick = () => {
        window.submits = (window.submits || 0) + 1;
        if (!window.hideReceipt) {
          dialog.hidden = true;
          document.querySelector('output').textContent = '发表成功';
        }
      };
    };
  };
};
</script>
"""

_PIXEL = base64.b64decode("R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7")


@pytest.fixture
def wechat_page():
    playwright = pytest.importorskip("playwright.sync_api")
    channel = os.getenv("WECHAT_TEST_BROWSER_CHANNEL")
    with playwright.sync_playwright() as runtime:
        if not channel and not Path(runtime.chromium.executable_path).is_file():
            pytest.skip("需要安装 Playwright Chromium 才能运行公众号浏览器测试")
        instance = runtime.chromium.launch(channel=channel, args=[
            "--no-proxy-server",
            "--host-resolver-rules=MAP mp.weixin.qq.com 127.0.0.1, MAP mmbiz.qpic.cn 127.0.0.1",
        ])
        try:
            yield instance.new_page()
        finally:
            instance.close()


@contextmanager
def _fake_wechat(monkeypatch, *, reject_upload=False):
    from playwright.sync_api import Response

    uploads, crops = [], []
    receipts = {}

    class Handler(BaseHTTPRequestHandler):
        def reply(self, body, content_type="text/html; charset=utf-8"):
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = urlsplit(self.path).path
            if path == "/":
                return self.reply(b"<script>history.replaceState(null, '', '/cgi-bin/home?token=testing')</script>")
            if path == "/cgi-bin/appmsg":
                return self.reply(_EDITOR.encode())
            if path.startswith("/mmbiz_jpg/"):
                return self.reply(_PIXEL, "image/gif")
            self.send_error(404)

        def do_POST(self):
            path = urlsplit(self.path).path
            body = self.rfile.read(int(self.headers["Content-Length"]))
            cdn = f"http://mmbiz.qpic.cn:{self.server.server_port}/mmbiz_jpg"
            if path == "/cgi-bin/filetransfer":
                uploads.append(body)
                payload = {"base_resp": {"ret": -1}} if reject_upload else {
                    "base_resp": {"ret": 0}, "cdn_url": f"{cdn}/image{len(uploads)}/0?from=upload",
                }
            elif path == "/cgi-bin/cropimage":
                crops.append(parse_qs(body.decode())["selected"][0])
                payload = {"base_resp": {"ret": 0}, "result": [{"file_id": "crop1", "cdnurl": f"{cdn}/crop1/0"}]}
            else:
                return self.send_error(404)
            receipts[path] = payload
            self.reply(json.dumps(payload).encode(), "application/json")

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        monkeypatch.setattr(browser, "_WECHAT_HOME", f"http://mp.weixin.qq.com:{server.server_port}/")
        response_json = Response.json

        def read_receipt(response):
            # Chromium may discard the local test response body after the editor consumes it.
            url = urlsplit(response.url)
            if url.port == server.server_port and url.path in receipts:
                return receipts[url.path]
            return response_json(response)

        monkeypatch.setattr(Response, "json", read_receipt)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield uploads, crops
        finally:
            server.shutdown()
            thread.join()


def test_wechat_publish_uploads_each_image_and_crops_the_selected_cover(wechat_page, monkeypatch, tmp_path):
    paths = [tmp_path / "first.gif", tmp_path / "cover.gif"]
    paths[0].write_bytes(_PIXEL)
    paths[1].write_bytes(_PIXEL + b"cover")

    body = "# 标题\n\n\n导语，保留**重点**。\n\n\n## 一、选书\n\n正文 <附件>\n\n![配图](/unused.png)"
    with _fake_wechat(monkeypatch) as (uploads, crops):
        result = browser.publish_wechat_article(
            wechat_page, "标题", "摘要", body, str(paths[1]), tmp_path / "qr.png", 90,
            images=list(map(str, paths)),
        )

    assert uploads == [_PIXEL, _PIXEL + b"cover"]
    assert crops == ["image2"]
    assert wechat_page.locator(".title-editor__input").inner_text() == "标题"
    prose = wechat_page.locator("#ueditor_0 .ProseMirror")
    paragraphs = prose.locator("p[style]")
    contents = paragraphs.all_text_contents()
    while contents and not contents[-1].strip():  # 编辑器插图时会在正文末尾补插入点。
        contents.pop()
    assert contents == ["导语，保留重点。", "一、选书", "正文 <附件>"]
    assert paragraphs.nth(0).locator("strong").inner_text() == "重点"
    assert paragraphs.nth(1).locator("strong").inner_text() == "一、选书"
    assert paragraphs.nth(2).evaluate("p => getComputedStyle(p).marginBottom") == "16px"
    assert wechat_page.evaluate("window.submits") == 1
    assert result["publish_status"] == "published"


def test_wechat_rejects_plain_text_paste_before_uploading(wechat_page, monkeypatch, tmp_path):
    path = tmp_path / "image.gif"
    path.write_bytes(_PIXEL)
    wechat_page.add_init_script("window.dropPasteFormatting = true")
    with _fake_wechat(monkeypatch) as (uploads, crops):
        with pytest.raises(RuntimeError, match="没有完整保留正文或小标题格式"):
            browser.publish_wechat_article(
                wechat_page, "标题", "", "## 小标题\n\n正文", str(path), tmp_path / "qr.png", 90,
            )
    assert not uploads and not crops
    assert wechat_page.evaluate("window.submits") is None


def test_wechat_rejected_upload_stops_before_publishing(wechat_page, monkeypatch, tmp_path):
    path = tmp_path / "image.gif"
    path.write_bytes(_PIXEL)

    with _fake_wechat(monkeypatch, reject_upload=True) as (uploads, crops):
        with pytest.raises(RuntimeError, match="第 1/1 张图失败：微信未接受正文图片上传"):
            browser.publish_wechat_article(
                wechat_page, "标题", "", "正文", str(path), tmp_path / "qr.png", 90,
            )

    assert uploads == [_PIXEL]
    assert not crops
    assert wechat_page.evaluate("window.submits") is None


def test_wechat_submit_marks_missing_confirmation_unknown(wechat_page, tmp_path):
    wechat_page.set_content(_EDITOR)
    wechat_page.evaluate("window.hideReceipt = true")

    result = browser._submit_wechat_article(wechat_page, tmp_path / "qr.png", timeout_ms=1500)

    assert result["publish_status"] == "unknown"
    assert "核对" in result["detail"]
    assert wechat_page.evaluate("window.submits") == 1


def test_wechat_keeps_verification_open_until_scan_completes(wechat_page, tmp_path):
    pixel = base64.b64encode(_PIXEL).decode()
    wechat_page.route("**/safe/safeqrcode", lambda r: r.fulfill(body=_PIXEL, content_type="image/gif"))
    wechat_page.set_content(f"""
      <button onclick="document.querySelector('.qrcode_scan').hidden = false">发表</button>
      <div class="qrcode_scan" hidden>
        <img class="js_qrcode" width="120" height="120" src="https://mp.weixin.qq.com/safe/safeqrcode"
             onerror="this.onerror=null;this.src='data:image/gif;base64,{pixel}'">
      </div>
      <output></output>
    """)
    qr_path = tmp_path / "qr.png"

    def scan():
        assert qr_path.is_file()
        wechat_page.evaluate("setTimeout(() => document.querySelector('output').textContent = '发表成功', 200)")

    result = browser._submit_wechat_article(wechat_page, qr_path, wait_seconds=2, on_scan=scan)

    assert result["publish_status"] == "published"


@pytest.mark.parametrize("new_record", [True, False])
def test_wechat_rechecks_history_when_publish_receipt_is_missing(wechat_page, monkeypatch, tmp_path, new_record):
    old = "https://mp.weixin.qq.com/s/prior"
    new = "https://mp.weixin.qq.com/s/current"
    new_row = f'<div class="publish_hover_content"><span>已发表</span><a class="weui-desktop-mass-appmsg__title" href="{new}"><span>相同标题</span></a></div>'
    history = f'''
      <div class="publish_hover_content"><span>已发表</span><a class="weui-desktop-mass-appmsg__title" href="{old}"><span>相同标题</span></a></div>
      <div class="publish_hover_content"><span>审核中</span><a class="weui-desktop-mass-appmsg__title" href="https://mp.weixin.qq.com/s/review"><span>相同标题</span></a></div>
      {new_row if new_record else ''}
    '''
    base = "http://mp.weixin.qq.com"
    monkeypatch.setattr(browser, "_WECHAT_HOME", f"{base}/cgi-bin/home")
    wechat_page.route("**/cgi-bin/appmsg", lambda r: r.fulfill(
        body=_EDITOR + "<script>window.hideReceipt = true</script>", content_type="text/html; charset=utf-8",
    ))
    wechat_page.route("**/cgi-bin/home", lambda r: r.fulfill(
        body='<a href="/cgi-bin/appmsgpublish">发表记录</a>', content_type="text/html; charset=utf-8",
    ))
    wechat_page.route("**/cgi-bin/appmsgpublish", lambda r: r.fulfill(
        body=history, content_type="text/html; charset=utf-8",
    ))
    wechat_page.goto(f"{base}/cgi-bin/appmsg")

    result = browser._submit_wechat_article(
        wechat_page, tmp_path / "qr.png", timeout_ms=1500, title="相同标题", history_before={old},
    )

    assert result["publish_status"] == ("published" if new_record else "unknown")
    assert result.get("article_url") == (new if new_record else None)
    assert result.get("history_before") == (None if new_record else [old])


def test_run_publish_forwards_images_to_wechat_publisher(monkeypatch):
    captured = {}
    monkeypatch.setattr(browser, "ensure_connected", lambda user_id, platform: None)
    monkeypatch.setattr(browser, "run_browser", lambda profile, worker: worker(object()))

    def fake_publish(page, title, digest, note, cover, qr_path, qr_wait, images, **kwargs):
        captured["images"] = images
        return {"publish_status": "published", "publish_error": "", "detail": "ok"}

    monkeypatch.setattr(browser, "publish_wechat_article", fake_publish)
    paths = ["/tmp/cover.jpg", "/tmp/body.jpg"]
    assert browser.run_publish("user-1", "wechat", "标题", "正文", [], paths, "摘要", paths[0], 90)["publish_status"] == "published"
    assert captured["images"] == paths
