"""发布风格档案。节点只读档案，不按平台写分支。"""
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class ImageSlotPlan:
    max_library_body: int
    pad_scene_until: int
    require_product_slot: bool
    max_slots: int


@dataclass(frozen=True)
class ContentStyleProfile:
    id: str
    label: str
    description: str
    topic_system_prompt: str
    article_system_prompt: str
    scene_system_prompt: str
    cover_prompt_template: str
    scene_prompt_template: str
    cover_reference_template: str
    scene_reference_template: str
    fallback_prompt: str
    reference_fallback: str
    cover_fallback_prompt: str
    cover_reference_fallback: str
    image_plan: ImageSlotPlan
    filename_prefix: str
    parses_digest: bool
    missing_asset_warning: str


def parse_digest_article(raw: str) -> tuple[str, str]:
    """拆公众号的「摘要 / 正文」。缺任一标签时原文不动，摘要为空。"""
    text = raw or ""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    digest_match = re.match(r"摘要[:：]\s*(.+)", normalized.lstrip())
    body_match = re.search(r"(?m)^正文[:：][ \t]*\n", normalized)
    if not digest_match or not body_match:
        return text, ""
    digest = digest_match.group(1).strip()[:120]
    article = normalized[body_match.end():].strip()
    return article, digest


def render_image_prompt(style: ContentStyleProfile, content: str, *, role: str, has_reference: bool) -> str:
    """按格子角色套封面或文内模板。"""
    if role == "cover":
        template = style.cover_reference_template if has_reference else style.cover_prompt_template
    else:
        template = style.scene_reference_template if has_reference else style.scene_prompt_template
    return template.replace("{content}", content)


def fallback_image_prompt(style: ContentStyleProfile, *, role: str, has_reference: bool) -> str:
    if role == "cover":
        return style.cover_reference_fallback if has_reference else style.cover_fallback_prompt
    return style.reference_fallback if has_reference else style.fallback_prompt
