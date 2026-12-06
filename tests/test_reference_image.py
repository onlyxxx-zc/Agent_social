"""商品实拍要变成方舟图片接口能接收的参考图。"""
from pathlib import Path

from app.services.image_service import ImageService, encode_reference_image


def test_local_static_jpeg_becomes_base64_reference(tmp_path):
    image = tmp_path / "images" / "fixtures" / "sku.jpg"
    image.parent.mkdir(parents=True)
    image.write_bytes(b"\xff\xd8\xff\xd9")

    value = encode_reference_image("/static/images/fixtures/sku.jpg", tmp_path)

    assert value.startswith("data:image/jpeg;base64,")


def test_public_url_is_passed_through(tmp_path):
    url = "https://cdn.example.com/product.jpg"
    assert encode_reference_image(url, tmp_path) == url


def test_missing_local_file_returns_none(tmp_path):
    assert encode_reference_image("/static/images/missing.jpg", tmp_path) is None


def test_generation_payload_includes_reference_image():
    service = ImageService()
    payload = service._generation_payload("窗边使用场景", "data:image/jpeg;base64,YQ==")
    assert payload["image"] == "data:image/jpeg;base64,YQ=="
    assert payload["prompt"] == "窗边使用场景"
    assert "image" not in service._generation_payload("只有场景")
