"""
应用配置模块
使用 pydantic-settings 管理环境变量
"""
from functools import lru_cache
from pathlib import Path
from typing import Literal
from pydantic_settings import BaseSettings, SettingsConfigDict

# graph_xiaohongshu/.env，不依赖启动时的当前目录
_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    """应用配置类"""
    
    model_config = SettingsConfigDict(
        env_file=_ENV_FILE if _ENV_FILE.is_file() else None,
        env_file_encoding="utf-8",
        extra="ignore"
    )
    
    # 应用配置
    app_name: str = "AI内容运营助手"
    debug: bool = True
    
    # 数据库配置 (SQLAlchemy AsyncIO)
    database_url: str = "postgresql+asyncpg://postgres:password@localhost:5432/aicontent"
    
    # PostgreSQL 连接配置 (psycopg3 / LangGraph Checkpointer)
    postgres_uri: str = "postgresql://postgres:password@localhost:5432/aicontent"

    # 产品介绍向量。未配置模型时，知识库只做编号和名称的精确匹配。
    embedding_model: str = ""
    embedding_dims: int = 0
    embedding_base_url: str = ""
    embedding_api_key: str = ""
    embedding_score_threshold: float = 0.55
    
    # ============== 日志配置 ==============
    # 日志级别: DEBUG, INFO, WARNING, ERROR
    log_level: str = "INFO"
    
    # 日志输出目标: file, loki, aliyun, volcengine
    # 目前支持 file，后续可扩展云服务
    log_target: Literal["file", "loki", "aliyun", "volcengine"] = "file"
    
    # 日志文件目录
    log_dir: str = "logs"
    
    # 是否输出 JSON 格式（文件始终是 JSON，此选项影响控制台）
    log_json: bool = False
    
    # 是否在控制台输出日志（开发时建议开启）
    log_console: bool = True
    
    # 是否启用 PII 脱敏（邮箱、信用卡、API Key、手机号）
    log_pii_anonymize: bool = True
    
    # 发布。sau 是本机的 social-auto-upload 命令；公众号两项都填了就走官方接口。
    publish_enabled: bool = True
    sau_bin: str = "sau"
    sau_account: str = "creator"
    sau_account_xiaohongshu: str = ""
    sau_account_douyin: str = ""
    sau_account_wechat: str = ""
    sau_workdir: str = ""
    sau_timeout_seconds: int = 240
    sau_qr_timeout_seconds: int = 180
    wechat_app_id: str = ""
    wechat_app_secret: str = ""
    wechat_author: str = ""

    # 创作者后台导出的表格放在这个目录。每天 metrics_import_hour 点导入一次。
    platform_metrics_dir: str = ""
    metrics_import_enabled: bool = True
    metrics_import_hour: int = 12

    # ============== JWT 认证配置 ==============
    jwt_secret_key: str = "your-super-secret-key-change-in-production-2024"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440  # 24小时
    
    @property
    def async_database_url(self) -> str:
        """获取异步数据库 URL"""
        return self.database_url


@lru_cache
def get_settings() -> Settings:
    """获取配置单例"""
    return Settings()


settings = get_settings()
