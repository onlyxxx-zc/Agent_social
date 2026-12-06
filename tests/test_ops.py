"""运营台把创作者后台的内容收成统一字段。"""
from datetime import date

from app.platforms.normalize import harvest_contents, harvest_fans, review_split


def test_harvest_reads_note_fields_and_fans():
    payload = {
        "account": {"fans": 1200},
        "contents": [
            {"title": "云感睡衣", "postDate": "2026-12-01", "read": 80, "likes": 4, "comments": 1, "collects": 2, "shares": 0, "fansGain": 3},
            {"title": "没有数据的标题"},
        ],
    }
    rows = harvest_contents("xiaohongshu", payload, "2026-12-02")
    assert rows == [{
        "platform": "xiaohongshu",
        "title": "云感睡衣",
        "snapshot_date": "2026-12-01",
        "source": "browser",
        "views": 80,
        "likes": 4,
        "comments": 1,
        "favorites": 2,
        "shares": 0,
        "follows": 3,
    }]
    assert harvest_fans(payload) == 1200


def test_review_splits_recent_best_and_worst():
    today = date(2026, 12, 2)
    contents = [
        {"title": "今天好", "snapshot_date": "2026-12-02", "views": 100, "likes": 10, "comments": 4, "favorites": 1},
        {"title": "今天差", "snapshot_date": "2026-12-01", "views": 2, "likes": 0, "comments": 0, "favorites": 0},
        {"title": "太早", "snapshot_date": "2026-10-01", "views": 999, "likes": 0, "comments": 0, "favorites": 0},
    ]
    result = review_split(contents, 7, today)
    assert [item["title"] for item in result["top"]] == ["今天好"]
    assert [item["title"] for item in result["bottom"]] == ["今天差"]
