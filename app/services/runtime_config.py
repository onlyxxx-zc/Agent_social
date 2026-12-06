"""页面上可改的运行配置。保存后立刻作用于当前进程，并写到 data/app_config/settings.json。"""
import json
import os
from pathlib import Path

from app.core.config import settings

FIELDS = (
    {"key": "LLM_API_KEY", "label": "模型密钥", "group": "模型", "secret": True},
    {"key": "LLM_BASE_URL", "label": "模型接口地址", "group": "模型"},
    {"key": "LLM_MODEL", "label": "写作模型", "group": "模型", "test": "chat"},
    {"key": "LLM_MODEL_FAST", "label": "快速模型", "group": "模型", "test": "chat_fast"},
    {"key": "LLM_TEMPERATURE", "label": "写作温度", "group": "模型"},
    {"key": "LLM_TEMPERATURE_FAST", "label": "快速温度", "group": "模型"},
    {"key": "LLM_TEMPERATURE_EXTRACT", "label": "提取温度", "group": "模型"},
    {"key": "LLM_THINKING", "label": "思考模式", "group": "模型", "hint": "只有填 enabled 才会附带思考参数。其它厂商留空或填 disabled"},
    {"key": "IMAGE_API_KEY", "label": "配图密钥", "group": "配图", "secret": True},
    {"key": "IMAGE_BASE_URL", "label": "配图接口地址", "group": "配图"},
    {"key": "IMAGE_MODEL", "label": "配图模型", "group": "配图", "test": "image"},
    {"key": "IMAGE_SIZE", "label": "配图尺寸", "group": "配图", "hint": "方舟填 2K，OpenAI 填 1024x1024，留空用厂商默认"},
    {"key": "EMBEDDING_API_KEY", "label": "向量密钥", "group": "知识库", "secret": True, "setting": "embedding_api_key"},
    {"key": "EMBEDDING_BASE_URL", "label": "向量接口地址", "group": "知识库", "setting": "embedding_base_url"},
    {"key": "EMBEDDING_MODEL", "label": "向量模型", "group": "知识库", "setting": "embedding_model", "test": "embedding", "hint": "普通模型走 /embeddings。名字含 vision 或 multimodal 时走多模态向量接口"},
    {"key": "EMBEDDING_DIMS", "label": "向量维度", "group": "知识库", "setting": "embedding_dims", "kind": "int"},
    {"key": "EMBEDDING_SCORE_THRESHOLD", "label": "匹配阈值", "group": "知识库", "setting": "embedding_score_threshold", "kind": "float"},
    {"key": "WECHAT_APP_ID", "label": "公众号 AppID", "group": "公众号", "setting": "wechat_app_id", "test": "wechat"},
    {"key": "WECHAT_APP_SECRET", "label": "公众号 AppSecret", "group": "公众号", "secret": True, "setting": "wechat_app_secret"},
    {"key": "WECHAT_AUTHOR", "label": "公众号作者", "group": "公众号", "setting": "wechat_author"},
    {"key": "PUBLISH_ENABLED", "label": "允许发布", "group": "发布", "setting": "publish_enabled", "kind": "bool"},
    {"key": "SAU_QR_TIMEOUT_SECONDS", "label": "公众号扫码等待秒数", "group": "发布", "setting": "sau_qr_timeout_seconds", "kind": "int"},
    {"key": "METRICS_IMPORT_ENABLED", "label": "每天导入运营数据", "group": "运营数据", "setting": "metrics_import_enabled", "kind": "bool"},
    {"key": "METRICS_IMPORT_HOUR", "label": "每天导入时刻", "group": "运营数据", "setting": "metrics_import_hour", "kind": "int"},
)

_SETTING_BY_KEY = {item["key"]: item.get("setting") for item in FIELDS}
_KIND_BY_KEY = {item["key"]: item.get("kind") or "str" for item in FIELDS}


def config_path() -> Path:
    return Path(__file__).resolve().parents[2] / "data" / "app_config" / "settings.json"


def current_values() -> dict[str, str]:
    stored = _read_stored()
    values = {}
    for item in FIELDS:
        key = item["key"]
        saved = stored.get(key)
        if saved not in (None, ""):
            values[key] = saved
            continue
        env = os.getenv(key)
        if env not in (None, ""):
            values[key] = env
            continue
        setting_name = item.get("setting")
        if setting_name and hasattr(settings, setting_name):
            current = getattr(settings, setting_name)
            if isinstance(current, bool):
                values[key] = "true" if current else "false"
            elif current is None:
                values[key] = ""
            else:
                values[key] = str(current)
        else:
            values[key] = ""
    return values


def public_fields() -> list[dict]:
    values = current_values()
    grouped: dict[str, list] = {}
    for item in FIELDS:
        grouped.setdefault(item["group"], []).append({
            "key": item["key"],
            "label": item["label"],
            "secret": bool(item.get("secret")),
            "kind": item.get("kind") or "str",
            "hint": item.get("hint") or "",
            "test": item.get("test") or "",
            "value": values.get(item["key"], ""),
        })
    return [{"group": name, "fields": fields} for name, fields in grouped.items()]


def save_values(updates: dict[str, str]) -> list[dict]:
    stored = _read_stored()
    allowed = {item["key"] for item in FIELDS}
    for key, value in updates.items():
        if key not in allowed:
            continue
        stored[key] = "" if value is None else str(value)
    _write_stored(stored)
    apply_stored(stored)
    return public_fields()


def apply_stored(stored: dict | None = None) -> None:
    data = _read_stored() if stored is None else stored
    for key, raw in data.items():
        if key not in _SETTING_BY_KEY:
            continue
        os.environ[key] = "" if raw is None else str(raw)
        setting_name = _SETTING_BY_KEY[key]
        if not setting_name or not hasattr(settings, setting_name):
            continue
        setattr(settings, setting_name, _cast(key, os.environ[key]))
    _reload_clients()


def _cast(key: str, raw: str):
    kind = _KIND_BY_KEY.get(key, "str")
    if kind == "bool":
        return str(raw).strip().lower() in {"1", "true", "yes", "on"}
    if kind == "int":
        try:
            return int(float(raw))
        except (TypeError, ValueError):
            return 0
    if kind == "float":
        try:
            return float(raw)
        except (TypeError, ValueError):
            return 0.0
    return raw


def _read_stored() -> dict[str, str]:
    path = config_path()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(key): "" if value is None else str(value) for key, value in data.items()}


def _write_stored(data: dict[str, str]) -> None:
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _reload_clients() -> None:
    from app.services.image_service import image_service
    from app.services.llm_service import llm_service

    llm_service.reload()
    image_service.reload()
