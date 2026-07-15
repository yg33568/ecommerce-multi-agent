"""
统一模型管理模块

为不同 Agent 提供不同类型的 LLM:

    cloud:  通义千问 (DashScope OpenAI-compatible)
            用于 → SQL Agent / Chart Agent / Prediction Agent / File Agent / Email Agent

    local:  Ollama qwen2:7b
            用于 → RAG Agent

用法:
    from app.utils.model_manager import get_model_manager

    mm = get_model_manager()
    cloud_llm = mm.get_llm("cloud")   # ChatOpenAI → 通义千问
    local_llm = mm.get_llm("local")   # ChatOllama → qwen2:7b
"""

from threading import Lock
from typing import Literal, Any

from loguru import logger

from app.config import get_settings

settings = get_settings()

# ──────────────────────────────────────────────
# 类型别名
# ──────────────────────────────────────────────

LLMType = Literal["cloud", "local"]

# Agent → 模型分配策略
AGENT_LLM_MAP: dict[str, LLMType] = {
    "sql_agent":        "cloud",
    "chart_agent":      "cloud",
    "prediction_agent": "cloud",
    "file_agent":       "cloud",
    "email_agent":      "cloud",
    "rag_agent":        "local",
}


# ──────────────────────────────────────────────
# ModelManager
# ──────────────────────────────────────────────

class ModelManager:
    """
    统一模型管理器

    特性:
    - 懒加载: 首次 get_llm() 时才初始化模型实例
    - 单例:   全局共享同一组 LLM 实例，避免重复创建连接
    - 缓存:   同一 type 重复调用返回同一实例
    """

    def __init__(self):
        self._cloud_llm: Any | None = None   # ChatOpenAI
        self._local_llm: Any | None = None   # ChatOllama
        self._lock = Lock()

    # ================================================================
    # 获取 LLM
    # ================================================================

    def get_llm(self, llm_type: LLMType):
        """
        根据类型获取 LLM 实例

        Args:
            llm_type: "cloud" → 通义千问  |  "local" → Ollama qwen2:7b

        Returns:
            ChatOpenAI 或 ChatOllama 实例
        """
        if llm_type == "cloud":
            return self._get_cloud_llm()
        elif llm_type == "local":
            return self._get_local_llm()
        else:
            raise ValueError(f"不支持的 LLM 类型: '{llm_type}'，可选: cloud / local")

    def get_llm_for_agent(self, agent_name: str):
        """
        根据 Agent 名称自动选择对应的 LLM

        Args:
            agent_name: sql_agent / chart_agent / rag_agent 等

        Returns:
            对应的 LLM 实例
        """
        llm_type = AGENT_LLM_MAP.get(agent_name, "cloud")  # 默认 cloud
        logger.debug(f"Agent '{agent_name}' → LLM type '{llm_type}'")
        return self.get_llm(llm_type)

    # ================================================================
    # 内部: 构建 LLM 实例
    # ================================================================

    def _get_cloud_llm(self):
        """获取通义千问 LLM (DashScope OpenAI-compatible) → ChatOpenAI"""
        if self._cloud_llm is None:
            with self._lock:
                if self._cloud_llm is None:
                    self._cloud_llm = self._build_cloud_llm()
                    logger.info(
                        f"通义千问初始化完成: model={settings.QWEN_MODEL} "
                        f"base_url={settings.QWEN_BASE_URL}"
                    )
        return self._cloud_llm

    def _get_local_llm(self):
        """获取本地 Ollama LLM → ChatOllama"""
        if self._local_llm is None:
            with self._lock:
                if self._local_llm is None:
                    self._local_llm = self._build_local_llm()
                    logger.info(
                        f"Ollama 初始化完成: model={settings.OLLAMA_MODEL} "
                        f"base_url={settings.OLLAMA_URL}"
                    )
        return self._local_llm

    # ================================================================
    # 内部: 构建器
    # ================================================================

    def _build_cloud_llm(self):
        """构建通义千问 ChatOpenAI 实例（懒加载导入）"""
        import os
        from langchain_openai import ChatOpenAI

        if not settings.QWEN_API_KEY:
            logger.warning("QWEN_API_KEY 未配置，通义千问将无法使用")

        # 修复 conda 环境 SSL_CERT_FILE 路径可能失效的问题
        ssl_cert = self._fix_ssl_cert()

        return ChatOpenAI(
            api_key=settings.QWEN_API_KEY or "sk-placeholder",
            base_url=settings.QWEN_BASE_URL,
            model=settings.QWEN_MODEL,
            temperature=0.3,
            max_tokens=4096,
            timeout=60,
            max_retries=2,
        )

    def _build_local_llm(self):
        """构建本地 Ollama 实例（懒加载导入）"""
        import os
        from langchain_ollama import ChatOllama

        # 修复 conda 环境 SSL_CERT_FILE 路径可能失效的问题
        ssl_cert = self._fix_ssl_cert()

        return ChatOllama(
            model=settings.OLLAMA_MODEL,
            base_url=settings.OLLAMA_URL,
            temperature=0.1,
            num_predict=2048,
            timeout=120,
        )

    @staticmethod
    def _fix_ssl_cert() -> str | None:
        """修复 conda 环境 SSL_CERT_FILE 指向不存在的文件"""
        import os
        cert_file = os.environ.get("SSL_CERT_FILE", "")
        if cert_file and not os.path.exists(cert_file):
            # 尝试系统证书
            candidates = [
                "/etc/ssl/certs/ca-certificates.crt",
                "/etc/ssl/cert.pem",
            ]
            for c in candidates:
                if os.path.exists(c):
                    os.environ["SSL_CERT_FILE"] = c
                    return c
            # 无可用证书则清除（httpx 会使用默认行为）
            del os.environ["SSL_CERT_FILE"]
        return cert_file if os.path.exists(cert_file) else None

    # ================================================================
    # 辅助
    # ================================================================

    def reset(self):
        """重置所有模型实例（配置变更后调用）"""
        self._cloud_llm = None
        self._local_llm = None
        logger.info("ModelManager 已重置")

    def status(self) -> dict:
        """返回当前模型状态"""
        return {
            "cloud": {
                "provider": "通义千问 (DashScope)",
                "model": settings.QWEN_MODEL,
                "base_url": settings.QWEN_BASE_URL,
                "ready": self._cloud_llm is not None,
            },
            "local": {
                "provider": "Ollama",
                "model": settings.OLLAMA_MODEL,
                "base_url": settings.OLLAMA_URL,
                "ready": self._local_llm is not None,
            },
            "agent_llm_map": AGENT_LLM_MAP,
        }


# ──────────────────────────────────────────────
# 全局单例
# ──────────────────────────────────────────────

_model_manager: ModelManager | None = None


def get_model_manager() -> ModelManager:
    """获取 ModelManager 单例"""
    global _model_manager
    if _model_manager is None:
        _model_manager = ModelManager()
    return _model_manager
