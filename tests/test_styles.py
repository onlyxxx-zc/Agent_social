import pytest

from app.graph.styles import get_style, parse_digest_article, render_image_prompt


def test_missing_style_is_xiaohongshu():
    assert get_style(None).id == "xiaohongshu"
    assert get_style("").id == "xiaohongshu"
    assert get_style("xiaohongshu").id == "xiaohongshu"


def test_named_styles_keep_their_own_ids():
    assert get_style("douyin").id == "douyin"
    assert get_style("wechat").id == "wechat"


def test_unknown_style_is_rejected():
    with pytest.raises(ValueError):
        get_style("zhihu")


def test_style_ids_are_unique_and_none_asks_for_a_digest():
    styles = [get_style("xiaohongshu"), get_style("douyin"), get_style("wechat")]
    assert len({style.id for style in styles}) == 3
    assert [style.parses_digest for style in styles] == [False, False, False]
    assert "摘要：" not in get_style("wechat").article_system_prompt


def test_digest_splits_summary_from_body():
    article, digest = parse_digest_article("摘要：这篇讲杯子怎么挑\n正文：\n## 先看杯口\n正文在这里")
    assert digest == "这篇讲杯子怎么挑"
    assert article == "## 先看杯口\n正文在这里"


def test_digest_keeps_original_when_a_label_is_missing():
    raw = "没有标签的正文"
    article, digest = parse_digest_article(raw)
    assert article == raw
    assert digest == ""


def test_digest_is_cut_at_120_characters():
    summary = "摘" * 130
    article, digest = parse_digest_article(f"摘要：{summary}\n正文：\n正文")
    assert len(digest) == 120
    assert article == "正文"


def test_douyin_copy_is_a_graphic_post():
    style = get_style("douyin")
    text = "\n".join([
        style.description,
        style.topic_system_prompt,
        style.article_system_prompt,
        style.scene_system_prompt,
        style.cover_prompt_template,
        style.fallback_prompt,
    ])
    assert "图文" in style.article_system_prompt
    for word in ("短视频", "口播", "字幕", "黄金3秒", "分镜", "拍摄"):
        assert word not in text


def test_image_templates_use_the_same_portrait_ratio():
    scene = "窗边的清晨"
    prompts = [
        render_image_prompt(get_style("xiaohongshu"), scene, role="cover", has_reference=False),
        render_image_prompt(get_style("douyin"), scene, role="cover", has_reference=False),
        render_image_prompt(get_style("wechat"), scene, role="cover", has_reference=False),
        render_image_prompt(get_style("wechat"), scene, role="scene", has_reference=False),
    ]
    for prompt in prompts:
        assert "3:4" in prompt
        assert "9:16" not in prompt
        assert "16:9" not in prompt
        assert "2.35:1" not in prompt
    assert "小红书" not in prompts[1]
    assert "小红书" not in prompts[2]
    assert "小红书" not in prompts[3]
