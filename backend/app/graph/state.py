"""
LangGraph 全局状态定义

所有节点共享此 TypedDict，通过键读写数据。
"""

from typing import Annotated, Any, TypedDict
from operator import add


class WorkflowState(TypedDict):
    """多 Agent 协同工作流状态"""

    # ── 输入 ──
    user_input: str                          # 用户原始输入
    previous_data: dict | None               # 上一轮缓存数据（图表追问用）

    # ── 安全 & 认证 ──
    username: str                            # 当前用户名
    role: str                                # 当前用户角色
    filtered_text: str                       # 敏感词过滤后的文本
    auth_ok: bool                            # 认证是否通过

    # ── 上下文 ──
    conversation_history: str                # 对话历史（用于多轮上下文）

    # ── 意图识别 ──
    intent: str                              # sql / sql_chart / knowledge / prediction / complex / unknown
    intent_confidence: float                 # 意图置信度
    chart_type: str | None                   # 用户指定的图表类型（line/bar/pie/scatter）

    # ── Agent 结果 ──
    sql_result: dict[str, Any] | None        # SQL Agent 输出
    chart_result: dict[str, Any] | None      # Chart Agent 输出
    general_result: dict[str, Any] | None    # General Agent 输出
    rag_result: dict[str, Any] | None        # RAG Agent 输出
    predict_result: dict[str, Any] | None    # Predict Agent 输出
    merged_result: dict[str, Any] | None     # 多 Agent 合并结果

    # ── 输出 ──
    final_output: str                        # 最终回复（过滤后）
    final_data: dict[str, Any] | None        # 最终结构化数据

    # ── 元信息 ──
    execution_log: Annotated[list[str], add]  # 执行日志（add = 追加）
    current_node: str                        # 当前所在节点
    error: str | None                        # 错误信息
    completed: bool                          # 是否完成
