from pathlib import Path

from app.graph.assets import asset_public_url


def test_static_file_keeps_static_url(tmp_path):
    image = tmp_path / "images" / "fixtures" / "sku.jpg"
    image.parent.mkdir(parents=True)
    image.write_bytes(b"img")
    url = asset_public_url("fix-1", str(image), "", tmp_path)
    assert url == "/static/images/fixtures/sku.jpg"


def test_outside_file_uses_asset_route(tmp_path):
    image = tmp_path / "outside.jpg"
    image.write_bytes(b"img")
    static_root = tmp_path / "static"
    static_root.mkdir()
    url = asset_public_url("fix-2", str(image), "", static_root)
    assert url == "/api/v1/assets/fix-2/file"


def test_stored_content_uses_asset_route(tmp_path):
    url = asset_public_url("fix-4", str(tmp_path / "sku.jpg"), "/static/images/fixtures/sku.jpg", tmp_path, has_content=True)
    assert url == "/api/v1/assets/fix-4/file"


def test_missing_path_keeps_http_url(tmp_path):
    url = asset_public_url("fix-3", "", "https://example.com/a.jpg", tmp_path)
    assert url == "https://example.com/a.jpg"
