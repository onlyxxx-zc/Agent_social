from app.graph.styles.base import (
    ContentStyleProfile,
    ImageSlotPlan,
    fallback_image_prompt,
    parse_digest_article,
    render_image_prompt,
)
from app.graph.styles.douyin import DOUYIN
from app.graph.styles.wechat import WECHAT
from app.graph.styles.xiaohongshu import XIAOHONGSHU

_STYLES = {
    XIAOHONGSHU.id: XIAOHONGSHU,
    DOUYIN.id: DOUYIN,
    WECHAT.id: WECHAT,
}


def get_style(style_id: str | None) -> ContentStyleProfile:
    """None 或空字符串返回小红书。未知 id 抛 ValueError。"""
    if style_id is None or str(style_id).strip() == "":
        return XIAOHONGSHU
    style = _STYLES.get(style_id)
    if style is None:
        raise ValueError(f"未知的发布风格: {style_id}")
    return style


__all__ = [
    "ContentStyleProfile",
    "ImageSlotPlan",
    "fallback_image_prompt",
    "get_style",
    "parse_digest_article",
    "render_image_prompt",
]
