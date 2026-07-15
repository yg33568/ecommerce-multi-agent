"""
应用配置管理
所有配置从 .env 文件读取，通过 pydantic-settings 管理
"""

from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """全局应用配置"""

    # --- App ---
    APP_NAME: str = "智汇电商"
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = True
    SECRET_KEY: str = "change-me"
    ENVIRONMENT: str = "development"

    # --- Database (默认 SQLite，生产环境改为 PostgreSQL) ---
    DATABASE_URL: str = "sqlite+aiosqlite:///./data/ecommerce.db"
    DATABASE_URL_SYNC: str = "sqlite:///./data/ecommerce.db"

    @property
    def is_sqlite(self) -> bool:
        return self.DATABASE_URL.startswith("sqlite")

    # --- 通义千问 (DashScope OpenAI-compatible) ---
    QWEN_API_KEY: str = ""
    QWEN_BASE_URL: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    QWEN_MODEL: str = "qwen-max"

    # --- Ollama (本地) ---
    OLLAMA_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "qwen2:7b"

    # --- AnythingLLM RAG ---
    ANYTHINGLLM_URL: str = "http://localhost:3001/api"
    ANYTHINGLLM_API_KEY: str = ""

    # --- SMTP Email ---
    SMTP_HOST: str = "smtp.qq.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = ""

    # --- JWT ---
    JWT_SECRET_KEY: str = "change-me-jwt-secret"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # --- CORS ---
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000"

    # --- Logging ---
    LOG_LEVEL: str = "INFO"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = True

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",")]


@lru_cache()
def get_settings() -> Settings:
    """获取配置单例"""
    return Settings()
