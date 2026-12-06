"""配置页保存后写到本地文件，并改到当前进程的设置上。"""
import os

from app.core.config import settings
from app.services.runtime_config import save_values


def test_save_wechat_author_without_touching_secrets(monkeypatch, tmp_path):
    path = tmp_path / "settings.json"
    monkeypatch.setattr("app.services.runtime_config.config_path", lambda: path)
    monkeypatch.setattr("app.services.runtime_config._reload_clients", lambda: None)
    monkeypatch.setattr(settings, "wechat_author", settings.wechat_author, raising=False)
    monkeypatch.setenv("WECHAT_AUTHOR", os.environ.get("WECHAT_AUTHOR", ""))

    save_values({"WECHAT_AUTHOR": "店长"})

    assert settings.wechat_author == "店长"
    assert os.environ["WECHAT_AUTHOR"] == "店长"
    assert "店长" in path.read_text(encoding="utf-8")
