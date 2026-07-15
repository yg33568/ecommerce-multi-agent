"""
File Agent — 文件解析与摘要 Agent

职责:
    接收上传文件，自动解析内容，调用 LLM 生成结构化摘要。

支持格式:
- PDF  (.pdf)
- Excel (.xlsx / .xls)
- CSV  (.csv)

流程:
    上传文件 → FileTool 解析 → LLM 生成摘要 → 返回结构化结果

用法:
    from app.agents.file_agent import FileAgent

    agent = FileAgent()
    result = await agent.run("path/to/file.pdf")
"""

from pathlib import Path
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from loguru import logger

from app.tools.file_tool import get_file_tool
from app.utils.model_manager import get_model_manager


# ──────────────────────────────────────────────
# 摘要 Prompt 模板
# ──────────────────────────────────────────────

SUMMARY_PROMPT = """你是一个专业的文档分析助手。请根据以下文件内容生成结构化摘要。

## 输出格式（严格按此结构）

### 文件概览
- 文件类型、规模（页数/行数/列数等）

### 核心内容
- 3-5个要点，每个要点一句话

### 关键数据
- 提取文件中最重要的数字/统计信息（如有）

### 建议（可选）
- 基于内容的1条实用建议

## 文件内容
{content}

## 请生成摘要（400字以内）
"""


# ──────────────────────────────────────────────
# FileAgent
# ──────────────────────────────────────────────

class FileAgent:
    """
    File Agent — 文件上传 → 解析 → 摘要

    Attributes:
        name: "file_agent"
        description: "文件处理与摘要"
    """

    name = "file_agent"
    description = "文件处理 Agent — 上传文件自动解析并生成摘要"

    def __init__(self):
        self.tool = get_file_tool()
        self._llm = None

    @property
    def llm(self):
        if self._llm is None:
            self._llm = get_model_manager().get_llm_for_agent("file_agent")
        return self._llm

    # ================================================================
    # 核心方法
    # ================================================================

    async def run(self, file_path: str | Path, generate_summary: bool = True) -> dict:
        """
        处理文件：解析 + 摘要

        Args:
            file_path:        文件路径
            generate_summary: 是否生成 LLM 摘要

        Returns:
            {
                "filename": str,
                "type": str,
                "file_size_kb": float,
                "structure": dict,
                "statistics": dict,
                "summary": str,         # LLM 生成的摘要
                "preview": str,         # 内容前 500 字
            }
        """
        logger.info(f"[FileAgent] processing: {file_path}")

        # 1. 解析文件
        parsed = self.tool.parse(file_path)
        if "error" in parsed:
            return parsed

        text = parsed.get("text", "")

        # 2. 生成摘要
        summary = ""
        if generate_summary and text.strip():
            summary = await self._summarize(text, parsed)

        return {
            **parsed,
            "summary": summary,
            "preview": text[:500] if text else "",
        }

    # ================================================================
    # 内部
    # ================================================================

    async def _summarize(self, content: str, meta: dict) -> str:
        """调用 LLM 生成文件摘要"""
        # 截断过长内容
        max_input = 6000
        truncated = content[:max_input]
        if len(content) > max_input:
            truncated += f"\n\n...(内容过长，已截断，原{len(content)}字符)"

        prompt = SUMMARY_PROMPT.format(content=truncated)

        try:
            messages = [
                SystemMessage(content="你是专业的文档分析助手。"),
                HumanMessage(content=prompt),
            ]
            response = await self.llm.ainvoke(messages)
            summary = response.content.strip()
            logger.info(f"[FileAgent] summary: {len(summary)} chars")
            return summary

        except Exception as e:
            logger.warning(f"[FileAgent] LLM 摘要生成失败: {e}")
            # 回退：生成基本摘要
            return self._fallback_summary(meta)

    def _fallback_summary(self, meta: dict) -> str:
        """无 LLM 时的基本摘要"""
        stats = meta.get("statistics", {})
        structure = meta.get("structure", {})

        parts = [f"文件类型: {meta.get('type', 'unknown')}"]
        parts.append(f"文件大小: {meta.get('file_size_kb', 0)} KB")

        tp = meta.get("type", "")
        if tp == "pdf":
            parts.append(f"页数: {stats.get('pages', '?')} 页")
            parts.append(f"文本量: {stats.get('chars', 0)} 字符")
        elif tp in ("excel", "csv"):
            parts.append(f"数据表: {stats.get('rows', '?')} 行 × {stats.get('cols', '?')} 列")
            if tp == "excel":
                parts.append(f"工作表数: {stats.get('sheets', 1)}")

        return " | ".join(parts)


# ──────────────────────────────────────────────
# 全局单例
# ──────────────────────────────────────────────

_file_agent: FileAgent | None = None


def get_file_agent() -> FileAgent:
    global _file_agent
    if _file_agent is None:
        _file_agent = FileAgent()
    return _file_agent
