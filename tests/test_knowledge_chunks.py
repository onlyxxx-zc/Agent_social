from app.graph.knowledge import (
    assign_product_id,
    build_search_text,
    choose_introduction,
    chunk_introduction,
    render_introduction,
)


def test_normalizes_crlf_blank_line_into_separate_paragraphs():
    left = "甲" * 500
    right = "乙" * 500
    chunks = chunk_introduction(left + "\r\n\r\n" + right)
    assert chunks == [left, right]


def test_bare_cr_becomes_a_line_break_inside_one_chunk():
    chunks = chunk_introduction("上一行\r下一行")
    assert chunks == ["上一行\n下一行"]


def test_hard_splits_long_paragraph_with_overlap():
    text = "".join(str(i % 10) for i in range(1600))
    chunks = chunk_introduction(text)
    assert chunks[0] == text[0:800]
    assert chunks[1][:80] == text[720:800]
    assert chunks[1][:80] == chunks[0][-80:]
    assert chunks[-1] == text[1440:]


def test_merges_short_paragraphs_under_limit():
    chunks = chunk_introduction("甲\n\n乙\n\n丙")
    assert chunks == ["甲\n\n乙\n\n丙"]


def test_search_text_includes_category_when_present():
    assert build_search_text("家居服", "云感睡衣", "面料柔软") == (
        "品类：家居服\n产品名：云感睡衣\n面料柔软"
    )


def test_search_text_omits_empty_category():
    assert build_search_text("  ", "马克杯", "容量 300ml") == "产品名：马克杯\n容量 300ml"


def test_same_product_id_keeps_latest_source():
    items = [
        _hit("old", "SKU-1", "甲", "2026-01-01T00:00:00Z", 0),
        _hit("new", "SKU-1", "甲", "2026-11-01T00:00:00Z", 0),
        _hit("new", "SKU-1", "甲", "2026-11-01T00:00:00Z", 1, text="第二段"),
    ]
    chosen, warning = choose_introduction(items, product_id="SKU-1", product_name="甲")
    assert warning == ""
    assert [item["source_id"] for item in chosen] == ["new", "new"]
    assert [item["chunk_index"] for item in chosen] == [0, 1]


def test_same_name_without_id_does_not_pick():
    items = [
        _hit("a", "", "同名", "2026-01-01T00:00:00Z", 0),
        _hit("b", "", "同名", "2026-11-01T00:00:00Z", 0),
    ]
    chosen, warning = choose_introduction(items, product_name="同名")
    assert chosen == []
    assert "同名" in warning


def test_source_id_wins_over_other_fields():
    items = [
        _hit("wanted", "SKU-9", "别的名字", "2026-01-01T00:00:00Z", 1, text="后"),
        _hit("wanted", "SKU-9", "别的名字", "2026-01-01T00:00:00Z", 0, text="前"),
        _hit("other", "SKU-9", "别的名字", "2026-12-01T00:00:00Z", 0),
    ]
    chosen, warning = choose_introduction(
        items, source_id="wanted", product_id="SKU-9", product_name="别的名字"
    )
    assert warning == ""
    assert [item["text"] for item in chosen] == ["前", "后"]


def test_blank_product_id_reuses_the_only_existing_one():
    existing = [{"product_id": "SKU-1"}, {"product_id": "SKU-1"}]
    assert assign_product_id("", existing) == "SKU-1"


def test_blank_product_id_is_generated_when_the_name_is_new_or_ambiguous():
    created = assign_product_id("  ", [])
    assert created and created != "SKU-1"
    assert assign_product_id("", [{"product_id": "A"}, {"product_id": "B"}]) != "A"
    assert assign_product_id("", [{"product_id": "A"}, {"product_id": "B"}]) != "B"


def test_explicit_product_id_is_kept():
    assert assign_product_id(" SKU-9 ", [{"product_id": "SKU-1"}]) == "SKU-9"


def test_render_introduction_truncates_and_flags():
    text, warnings = render_introduction([{"text": "字" * 4001}])
    assert len(text) == 4000
    assert warnings


def _hit(source_id, product_id, product_name, created_at, chunk_index, text="正文"):
    return {
        "key": f"{source_id}:{chunk_index}",
        "source_id": source_id,
        "product_id": product_id,
        "product_name": product_name,
        "category": "",
        "title": product_name,
        "text": text,
        "created_at": created_at,
        "chunk_index": chunk_index,
        "score": None,
    }
