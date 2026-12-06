from app.graph.images import assemble_slots, product_reference, revision_prompt
from app.graph.styles import get_style


def _slots(assets, style_id="xiaohongshu"):
    return assemble_slots(assets, get_style(style_id).image_plan)


def test_no_assets_generates_cover_and_scene_and_marks_product_missing():
    slots = _slots([])
    assert [(slot["role"], slot["source"]) for slot in slots] == [
        ("cover", "generated"),
        ("scene", "generated"),
        ("product", "missing"),
    ]


def test_library_cover_product_and_scene_keep_library_sources():
    slots = _slots([
        _asset("p", "product"),
        _asset("c", "cover"),
        _asset("s", "scene"),
    ])
    assert [(slot["role"], slot["source"], slot["asset_id"]) for slot in slots] == [
        ("cover", "library", "c"),
        ("product", "library", "p"),
        ("scene", "library", "s"),
    ]


def test_detail_counts_toward_product_photos():
    slots = _slots([_asset("d", "detail")])
    assert ("detail", "library", "d") in [
        (slot["role"], slot["source"], slot["asset_id"]) for slot in slots
    ]
    assert ("product", "missing") not in [(slot["role"], slot["source"]) for slot in slots]


def test_caps_product_and_detail_at_three_and_total_at_six():
    assets = [_asset(f"p{i}", "product") for i in range(5)]
    assets += [_asset(f"d{i}", "detail") for i in range(4)]
    assets.append(_asset("c", "cover"))
    slots = _slots(assets)
    body = [slot for slot in slots if slot["role"] in ("product", "detail") and slot["source"] == "library"]
    assert len(body) == 3
    assert len(slots) <= 6
    assert slots[0]["role"] == "cover"


def test_product_reference_prefers_product_photo_over_detail():
    slots = _slots([
        _asset("d", "detail"),
        _asset("p", "product"),
    ])
    assert product_reference(slots) == "/img/p"


def test_product_reference_is_empty_without_a_library_photo():
    assert product_reference(_slots([])) == ""


def test_douyin_uses_the_same_image_grid_as_xiaohongshu():
    assert _slots([], "douyin") == _slots([])
    assets = [_asset(f"p{index}", "product") for index in range(3)]
    assert _slots(assets, "douyin") == _slots(assets)


def test_wechat_without_assets_asks_for_cover_scene_and_a_missing_product():
    slots = _slots([], "wechat")
    assert [(slot["role"], slot["source"]) for slot in slots] == [
        ("cover", "generated"),
        ("scene", "generated"),
        ("product", "missing"),
    ]


def test_revision_prompt_keeps_the_scene_and_uses_the_latest_feedback():
    assert revision_prompt("机场拉杆箱", "人离箱子远一点") == "机场拉杆箱。按这个修改再生成一版：人离箱子远一点"
    assert revision_prompt("机场拉杆箱", "箱壳再亮一点") == "机场拉杆箱。按这个修改再生成一版：箱壳再亮一点"


def _asset(asset_id, role):
    return {
        "asset_id": asset_id,
        "url": f"/img/{asset_id}",
        "role": role,
        "product_id": "SKU",
    }
