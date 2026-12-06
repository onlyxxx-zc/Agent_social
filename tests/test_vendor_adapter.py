"""配图请求按厂商收口，连通性测试只拼地址，不发出真实请求。"""
from app.services.connectivity import join_url
from app.services.image_service import ImageService


def test_chat_url_appends_once():
    assert join_url("https://api.example.com/v1", "/chat/completions").endswith("/chat/completions")
    assert join_url("https://api.example.com/v1/chat/completions", "/chat/completions").count("/chat/completions") == 1


def test_generic_image_payload_drops_vendor_fields(monkeypatch):
    monkeypatch.setenv("IMAGE_API_KEY", "sk-test")
    monkeypatch.setenv("IMAGE_BASE_URL", "https://api.openai.com/v1")
    monkeypatch.setenv("IMAGE_SIZE", "")
    payload = ImageService()._generation_payload("方块")
    assert "watermark" not in payload
    assert "size" not in payload
    assert "stream" not in payload


def test_volc_image_payload_keeps_size(monkeypatch):
    monkeypatch.setenv("IMAGE_API_KEY", "sk-test")
    monkeypatch.setenv("IMAGE_BASE_URL", "https://ark.cn-beijing.volces.com/api/v3")
    monkeypatch.setenv("IMAGE_SIZE", "")
    payload = ImageService()._generation_payload("方块")
    assert payload["size"] == "2K"
    assert payload["watermark"] is False
