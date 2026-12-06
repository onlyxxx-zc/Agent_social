"""运营台内容的产品图封面匹配与手动覆盖测试。"""
from app.services.content_covers import (
    cover_key,
    load_cover_overrides,
    match_asset_by_text,
    match_product_asset_for_content,
    save_cover_override,
)

ASSETS = [
    {
        "asset_id": "fix-SKU-1001",
        "product_id": "SKU-1001",
        "product_name": "云感睡衣套装",
        "role": "product",
        "url": "/api/v1/assets/fix-SKU-1001/file",
    },
    {
        "asset_id": "fix-SKU-1008",
        "product_id": "SKU-1008",
        "product_name": "阅读台灯",
        "role": "product",
        "url": "/api/v1/assets/fix-SKU-1008/file",
    },
    {
        "asset_id": "fix-SKU-1011",
        "product_id": "SKU-1011",
        "product_name": "登机行李箱",
        "role": "product",
        "url": "/api/v1/assets/fix-SKU-1011/file",
    },
    {
        "asset_id": "fix-SKU-1011-cover",
        "product_id": "SKU-1011",
        "product_name": "登机行李箱",
        "role": "cover",
        "url": "/api/v1/assets/fix-SKU-1011-cover/file",
    },
    {
        "asset_id": "fix-SKU-1009",
        "product_id": "SKU-1009",
        "product_name": "轻量跑鞋",
        "role": "product",
        "url": "/api/v1/assets/fix-SKU-1009/file",
    },
]


def test_matches_workflow_thread_and_prefers_cover_role():
    threads = [
        {
            "thread_id": "u1_t1",
            "product_name": "登机行李箱",
            "content_style": "xiaohongshu",
            "selected_topic": "后悔没早知道的登机箱技巧",
            "updated_at": "2026-12-03T05:26:43+00:00",
        }
    ]
    hit = match_product_asset_for_content(
        "xiaohongshu",
        "后悔没早知道的登机箱技巧",
        manual_asset_id="",
        threads=threads,
        assets=ASSETS,
    )
    assert hit is not None
    assert hit["asset_id"] == "fix-SKU-1011-cover"
    assert hit["source"] == "thread"


def test_matches_truncated_xhs_title_from_thread():
    long_topic = "后悔没早知道的登机箱收纳和选箱技巧分享给你"
    threads = [
        {
            "thread_id": "u1_t2",
            "product_name": "登机行李箱",
            "content_style": "xiaohongshu",
            "selected_topic": long_topic,
            "updated_at": "2026-12-03T06:00:00+00:00",
        }
    ]
    hit = match_product_asset_for_content(
        "xhs",
        long_topic[:20],
        manual_asset_id="",
        threads=threads,
        assets=ASSETS,
    )
    assert hit is not None
    assert hit["product_id"] == "SKU-1011"
    assert hit["source"] == "thread"


def test_fallback_title_match_handles_abbreviation_without_false_positive():
    hit = match_asset_by_text("后悔没早知道的登机箱技巧", ASSETS)
    assert hit is not None
    assert hit["product_id"] == "SKU-1011"

    shoes = match_asset_by_text("新手第一次买跑鞋怎么避坑", ASSETS)
    assert shoes is not None
    assert shoes["product_id"] == "SKU-1009"

    # "阅读" 是 "阅读台灯" 的前缀不是核心品类名，不能误匹配到运营复盘标题
    assert match_asset_by_text("怎么提高小红书阅读量", ASSETS) is None
    # "套装" 是泛化后缀，不能误匹配
    assert match_asset_by_text("今天买了一套好看的套装", ASSETS) is None


def test_manual_override_beats_auto_and_persists(tmp_path, monkeypatch):
    monkeypatch.setattr("app.services.content_covers.sessions_root", lambda: tmp_path)
    save_cover_override("user-1", "xhs", "后悔没早知道的登机箱技巧", "fix-SKU-1009")
    overrides = load_cover_overrides("user-1")
    key = cover_key("xiaohongshu", "后悔没早知道的登机箱技巧")
    assert overrides[key] == "fix-SKU-1009"

    threads = [
        {
            "thread_id": "u1_t1",
            "product_name": "登机行李箱",
            "content_style": "xiaohongshu",
            "selected_topic": "后悔没早知道的登机箱技巧",
            "updated_at": "2026-12-03T05:26:43+00:00",
        }
    ]
    hit = match_product_asset_for_content(
        "xiaohongshu",
        "后悔没早知道的登机箱技巧",
        manual_asset_id=overrides.get(key, ""),
        threads=threads,
        assets=ASSETS,
    )
    assert hit is not None
    assert hit["asset_id"] == "fix-SKU-1009"
    assert hit["source"] == "manual"

    # 清空手动选择后回到自动匹配
    cleared = save_cover_override("user-1", "xiaohongshu", "后悔没早知道的登机箱技巧", "")
    assert key not in cleared
