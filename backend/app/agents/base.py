"""
Agent 基类 - 所有AI Agent的抽象基类

提供:
- LLM 初始化 (云端 + 本地)
- RAG 检索接口
- 状态管理
- 日志记录
"""

from abc import ABC, abstractmethod
from typing import Any, Optional
from loguru import logger


class BaseAgent(ABC):
    """
    Agent 抽象基类

    所有专业化 Agent 必须继承此类并实现:
      - name:          Agent 唯一标识
      - description:   Agent 职责描述
      - system_prompt: 系统提示词
      - execute():     核心执行逻辑
    """

    def __init__(self):
        self._llm = None          # 云端大模型实例
        self._local_llm = None    # 本地 Ollama 模型实例
        self._rag_retriever = None  # RAG 检索器
        self._state: dict[str, Any] = {}

    # ============================================================
    # 抽象属性 & 方法 (子类必须实现)
    # ============================================================

    @property
    @abstractmethod
    def name(self) -> str:
        """Agent 唯一标识"""
        ...

    @property
    @abstractmethod
    def description(self) -> str:
        """Agent 职责描述"""
        ...

    @property
    @abstractmethod
    def system_prompt(self) -> str:
        """系统提示词"""
        ...

    @abstractmethod
    async def execute(self, input_data: dict[str, Any]) -> dict[str, Any]:
        """
        核心执行逻辑 - 每个 Agent 必须实现

        Args:
            input_data: 输入数据（自然语言或结构化数据）

        Returns:
            处理结果 dict
        """
        ...

    # ============================================================
    # 通用方法
    # ============================================================

    def log(self, message: str, level: str = "INFO"):
        """统一日志输出"""
        logger.log(level, f"[{self.name}] {message}")

    def update_state(self, key: str, value: Any):
        """更新 Agent 状态"""
        self._state[key] = value

    def get_state(self, key: str, default: Any = None) -> Any:
        """获取 Agent 状态"""
        return self._state.get(key, default)

    def clear_state(self):
        """清空 Agent 状态"""
        self._state.clear()

    # --- LLM 初始化 (后续实现) ---
    # async def _init_cloud_llm(self): ...
    # async def _init_local_llm(self): ...
    # async def _init_rag_retriever(self): ...

    # --- 工具调用 ---
    # def register_tool(self, tool: BaseTool): ...
    # async def call_tool(self, tool_name: str, **kwargs): ...
