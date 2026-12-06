"""把已审过的标题、正文和配图整理成发布命令。不访问平台。"""
import re
import shutil
import unicodedata
from pathlib import Path

from markdown_it import MarkdownIt

TITLE_LIMITS = {
    "xiaohongshu": 20,
    "douyin": 30,
    "wechat": 64,
}

# 小红书正文最多 1000 字，抖音图文描述也是 1000 字。超了平台会拦下来，点了发布也没反应。
BODY_LIMITS = {
    "xiaohongshu": 1000,
    "douyin": 1000,
}
_SECRET_WORDS = ("cookie", "token", "secret", "appsecret", "authorization", "access_token")
_TAG_LINE = re.compile(r"(?:#[^\s#]+\s*)+")
_TAG = re.compile(r"#([^\s#]{1,20})")
_WECHAT_MARKDOWN = MarkdownIt("commonmark", {"html": False, "breaks": True})
_WECHAT_MARKDOWN.renderer.rules["image"] = lambda *_: ""
_WECHAT_PARAGRAPH = '<p style="margin:0 0 16px;line-height:1.75;"><span style="font-size:16px;">'
_WECHAT_HEADING = (
    '<p style="margin:24px 0 10px;line-height:1.5;">'
    '<strong><span style="font-size:18px;">'
)
_WECHAT_MARKDOWN.renderer.rules.update({
    "heading_open": lambda *_: _WECHAT_HEADING,
    "heading_close": lambda *_: "</span></strong></p>",
    "paragraph_open": lambda tokens, index, *_: "" if tokens[index].hidden else _WECHAT_PARAGRAPH,
    "paragraph_close": lambda tokens, index, *_: "" if tokens[index].hidden else "</span></p>",
})


def clip_text(value: str, limit: int) -> str:
    text = " ".join((value or "").split())
    if len(text) <= limit:
        return text
    return text[:limit]


def extract_tags(text: str, limit: int = 5) -> list[str]:
    tags = []
    for raw in _TAG.findall(text or ""):
        tag = raw.strip("，,。.!！").replace(",", "").replace("，", "")
        if tag and tag not in tags:
            tags.append(tag)
        if len(tags) >= limit:
            break
    return tags


def note_body(text: str) -> str:
    lines = (text or "").strip().splitlines()
    while lines and _TAG_LINE.fullmatch(lines[-1].strip()):
        lines.pop()
    return "\n".join(lines).strip()


def plain_note(text: str) -> str:
    """小红书、抖音不认 markdown，把 # 标题和 ** 加粗去掉，别让它们原样出现在正文里。"""
    lines = []
    for raw in (text or "").splitlines():
        line = re.sub(r"^#{1,6}\s*", "", raw.strip())
        line = line.replace("**", "").replace("__", "")
        if line.startswith(("- ", "* ")):
            line = "· " + line[2:]
        lines.append(line)
    return "\n".join(lines).strip()


def note_metrics(article: str, style: str) -> dict:
    """按平台口径量正文：去掉 markdown、摘掉话题，话题单独算字数。

    小红书正文 1000 字是「正文 + 话题」一起算的，所以这里把两者加起来。
    """
    plain = plain_note(note_body(article))
    tags = extract_tags(article)
    body = _TAG_LINE.sub("", plain).strip()
    tag_chars = sum(len(tag) + 2 for tag in tags)
    limit = BODY_LIMITS.get(style, 0)
    total = len(body) + tag_chars
    return {
        "body": body,
        "tags": tags,
        "body_chars": len(body),
        "tag_chars": tag_chars,
        "total": total,
        "limit": limit,
        "overflow": max(0, total - limit) if limit else 0,
    }


def body_budget(article: str, style: str, margin: int = 20) -> int:
    """在平台上限之内，这篇正文还能写多少字（给话题和误差留出余量）。"""
    limit = BODY_LIMITS.get(style)
    if not limit:
        return 0
    metrics = note_metrics(article, style)
    return max(200, limit - metrics["tag_chars"] - margin)


def clip_note(text: str, limit: int, reserve: int = 0) -> str:
    """按平台字数上限截断正文。整段整段地丢，尽量别把一句话砍成半截。"""
    body = (text or "").strip()
    budget = max(80, limit - max(0, reserve))
    if len(body) <= budget:
        return body
    # 先按空行切成块，能整块留下的就留下，砍在段落边界上读起来不突兀
    blocks = [block.strip() for block in re.split(r"\n\s*\n", body) if block.strip()]
    kept: list[str] = []
    used = 0
    for block in blocks:
        extra = len(block) + (2 if kept else 0)
        if used + extra > budget:
            break
        kept.append(block)
        used += extra
    if kept and used >= budget * 0.55:
        return "\n\n".join(kept)
    # 段落太长塞不下，退回到整句切
    cut = body[:budget]
    for mark in ("。", "！", "？", "；", "\n", "，", " "):
        index = cut.rfind(mark)
        if index >= budget * 0.6:
            return cut[: index + 1].rstrip()
    return cut.rstrip()


def clip_article(article: str, style: str) -> str:
    """兜底：正文超上限时按段落裁，话题标签原样接回去（不占正文预算）。"""
    limit = BODY_LIMITS.get(style)
    if not limit:
        return article
    metrics = note_metrics(article, style)
    if metrics["total"] <= limit:
        return article
    body = clip_note(note_body(article), limit, reserve=metrics["tag_chars"])
    if metrics["tags"]:
        return f"{body}\n\n{' '.join('#' + tag for tag in metrics['tags'])}"
    return body


def digest_text(article: str, meta: dict | None, limit: int = 120) -> str:
    digest = ""
    if isinstance(meta, dict):
        digest = str(meta.get("digest") or "").strip()
    if not digest:
        plain = re.sub(r"[#>*`\[\]]", "", note_body(article))
        digest = " ".join(plain.split())
    return clip_text(digest, limit)


_ASSET_SUFFIX = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
    "image/bmp": ".bmp",
}


def resolve_public_image(url: str, static_root: Path, scratch: Path | None = None) -> Path | None:
    """把配图地址换成上传能读的本地文件。素材库的图在数据库里，先落到临时目录。"""
    raw = (url or "").split("?", 1)[0].strip()
    if not raw:
        return None
    if raw.startswith("/static/"):
        candidate = static_root / raw.removeprefix("/static/").lstrip("/")
        return candidate if candidate.is_file() else None
    if raw.startswith("/api/v1/assets/"):
        return _materialize_asset(raw, scratch or static_root.parent / ".publish_cache")
    candidate = Path(raw)
    if not candidate.is_file():
        candidate = static_root / raw.lstrip("/")
    if candidate.is_file():
        return candidate
    return None


def _materialize_asset(reference: str, scratch: Path) -> Path | None:
    """素材图存在 product_assets.content 里，发布前写到本地，浏览器才能选中它。"""
    from app.graph.assets import asset_bytes_for_url, asset_file_for_url, asset_id_from_url

    on_disk = asset_file_for_url(reference)
    if on_disk is not None:
        return on_disk
    loaded = asset_bytes_for_url(reference)
    if loaded is None:
        return None
    content, mime = loaded
    asset_id = asset_id_from_url(reference) or "asset"
    suffix = _ASSET_SUFFIX.get((mime or "").lower(), ".jpg")
    scratch.mkdir(parents=True, exist_ok=True)
    target = scratch / f"{asset_id}{suffix}"
    if not target.is_file() or target.stat().st_size != len(content):
        target.write_bytes(content)
    return target


def collect_images(state: dict, static_root: Path, scratch: Path | None = None) -> list[Path]:
    paths = []
    slots = state.get("post_images") or []
    if slots:
        urls = [
            "" if slot.get("source") == "missing" else (slot.get("url") or "")
            for slot in slots
        ]
    else:
        urls = list(state.get("image_urls") or [])
    for url in urls:
        found = resolve_public_image(url, static_root, scratch)
        if found is not None:
            paths.append(found)
    return paths


def build_note_command(binary: str, account: str, style: str, title: str, note: str, tags: list[str], images: list[Path]) -> list[str]:
    command = [
        binary,
        style,
        "upload-note",
        "--account",
        account,
        "--images",
        *[str(path) for path in images],
        "--title",
        title,
        "--note",
        note,
    ]
    if tags:
        command.extend(["--tags", ",".join(tags)])
    return command


def build_wechat_command(
    binary: str,
    account: str,
    title: str,
    content_file: Path,
    digest: str,
    cover: Path | None,
    qr_timeout: int,
) -> list[str]:
    command = [
        binary,
        "wechat",
        "upload-article",
        "--account",
        account,
        "--title",
        title,
        "--content-file",
        str(content_file),
        "--digest",
        digest,
        "--qr-timeout",
        str(qr_timeout),
    ]
    if cover is not None:
        command.extend(["--cover", str(cover)])
    return command


def write_wechat_markdown(directory: Path, article: str, images: list[Path]) -> tuple[Path, Path | None]:
    directory.mkdir(parents=True, exist_ok=True)
    cover = None
    lines = [note_body(article), ""]
    for index, source in enumerate(images, start=1):
        suffix = source.suffix.lower() if source.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp", ".gif"} else ".jpg"
        target = directory / f"img-{index}{suffix}"
        shutil.copyfile(source, target)
        if index == 1:
            cover = target
            continue
        lines.append(f"![配图]({target.name})")
        lines.append("")
    article_path = directory / "article.md"
    article_path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")
    return article_path, cover


def _title_key(text: str) -> str:
    return "".join(unicodedata.normalize("NFKC", text).split())


def markdown_to_html(article: str, title: str = "") -> str:
    """公众号浏览器和官方接口共用的正文。配图另外通过微信上传。"""
    source = (article or "").strip().lstrip("\ufeff")
    # 模型偶尔用 Markdown 代码围栏包住整篇文章。
    wrapped = re.fullmatch(r"`{3,}(?:markdown|md)[ \t]*\r?\n(.*)\r?\n`{3,}", source, re.I | re.S)
    if wrapped:
        source = wrapped[1]
    tokens = _WECHAT_MARKDOWN.parse(source)
    title_key = _title_key(title)
    if len(tokens) >= 3 and tokens[0].type in {"heading_open", "paragraph_open"}:
        inline = tokens[1]
        heading_text = "".join(child.content for child in inline.children or [] if child.type in {"text", "code_inline"})
        if (title_key and inline.type == "inline" and "\n" not in inline.content
                and _title_key(heading_text) == title_key):
            tokens = tokens[3:]

    # 只有图片的段落也要移除，避免在微信正文里留下空白块。
    image_paragraphs = set()
    for index, token in enumerate(tokens[:-2]):
        if token.type != "paragraph_open":
            continue
        children = tokens[index + 1].children or []
        if children and all(
            child.type == "image"
            or child.type in {"softbreak", "hardbreak"}
            or (child.type == "text" and not child.content.strip())
            for child in children
        ):
            image_paragraphs.update((index, index + 1, index + 2))
    body_tokens = [token for index, token in enumerate(tokens) if index not in image_paragraphs]
    return _WECHAT_MARKDOWN.renderer.render(body_tokens, _WECHAT_MARKDOWN.options, {})


def public_log(text: str, limit: int = 500) -> str:
    kept = []
    for line in (text or "").splitlines():
        lowered = line.lower()
        if any(word in lowered for word in _SECRET_WORDS):
            continue
        kept.append(line)
    cleaned = "\n".join(kept).strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[-limit:]


def interpret_sau_result(returncode: int, stdout: str, stderr: str) -> dict:
    blob = f"{stdout or ''}\n{stderr or ''}"
    lowered = blob.lower()
    detail = public_log(blob)
    if "awaiting_admin_qr" in lowered:
        return {"publish_status": "awaiting_scan", "publish_error": "", "detail": detail}
    if "submission_unknown" in lowered:
        return {
            "publish_status": "unknown",
            "publish_error": "平台没有确认是否发表成功。请到创作者后台按标题核对，不要马上重发。",
            "detail": detail,
        }
    if returncode == 0:
        return {"publish_status": "published", "publish_error": "", "detail": detail}
    return {
        "publish_status": "failed",
        "publish_error": detail or f"发布命令退出码 {returncode}",
        "detail": detail,
    }
