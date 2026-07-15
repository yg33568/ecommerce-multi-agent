"""
AnythingLLM API 客户端

功能:
- 调用 AnythingLLM workspace 进行 RAG 问答
- 支持文档上传和管理
- 自动回退到本地模式（无 AnythingLLM 时使用文档关键词匹配）

用法:
    from app.utils.anythingllm_client import AnythingLLMClient

    client = AnythingLLMClient()
    result = await client.chat("手机退货规则是什么？")
    # → {"answer": "...", "sources": ["退换货政策.md", ...]}
"""

import os
from pathlib import Path
from typing import Any

import httpx
from loguru import logger

from app.config import get_settings

settings = get_settings()


# ──────────────────────────────────────────────
# AnythingLLMClient
# ──────────────────────────────────────────────

class AnythingLLMClient:
    """AnythingLLM API 客户端"""

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        workspace_slug: str = "ecommerce",
    ):
        self.base_url = (base_url or settings.ANYTHINGLLM_URL).rstrip("/")
        self.api_key = api_key or settings.ANYTHINGLLM_API_KEY
        self.workspace_slug = workspace_slug
        self._available: bool | None = None  # 延迟检测

    # ================================================================
    # 健康检查
    # ================================================================

    async def is_available(self) -> bool:
        """检测 AnythingLLM 是否可达"""
        if self._available is not None:
            return self._available
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                r = await client.get(
                    f"{self.base_url}/v1/auth",
                    headers=self._headers(),
                )
                self._available = r.status_code < 500
        except Exception:
            self._available = False
            logger.warning("AnythingLLM 不可达，将使用本地模式")
        return self._available

    # ================================================================
    # 核心: RAG 问答
    # ================================================================

    async def chat(self, question: str, mode: str = "query") -> dict[str, Any]:
        """
        向 AnythingLLM workspace 发送问题

        Args:
            question: 用户问题
            mode:     "query" (仅检索) 或 "chat" (对话含历史)

        Returns:
            {"answer": str, "sources": [{"title": str, "text": str}, ...]}
        """
        if not await self.is_available():
            return await self._local_fallback(question)

        try:
            async with httpx.AsyncClient(timeout=60) as client:
                payload = {
                    "message": question,
                    "mode": mode,
                }
                r = await client.post(
                    f"{self.base_url}/v1/workspace/{self.workspace_slug}/chat",
                    headers=self._headers(),
                    json=payload,
                )
                r.raise_for_status()
                data = r.json()

                return {
                    "answer": data.get("textResponse", ""),
                    "sources": data.get("sources", []),
                }

        except Exception as e:
            logger.error(f"AnythingLLM 调用失败: {e}")
            return await self._local_fallback(question)

    # ================================================================
    # 文档管理
    # ================================================================

    async def upload_document(self, filepath: str) -> dict:
        """上传文档到 AnythingLLM workspace"""
        if not await self.is_available():
            return {"error": "AnythingLLM 不可达"}

        try:
            async with httpx.AsyncClient(timeout=30) as client:
                with open(filepath, "rb") as f:
                    r = await client.post(
                        f"{self.base_url}/v1/document/upload",
                        headers=self._headers(),
                        files={"file": (Path(filepath).name, f)},
                    )
                r.raise_for_status()
                data = r.json()
                logger.info(f"文档上传成功: {Path(filepath).name}")
                return data
        except Exception as e:
            logger.error(f"文档上传失败: {e}")
            return {"error": str(e)}

    async def list_documents(self) -> list[dict]:
        """列出 workspace 中的所有文档"""
        if not await self.is_available():
            return []
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                r = await client.get(
                    f"{self.base_url}/v1/workspace/{self.workspace_slug}/documents",
                    headers=self._headers(),
                )
                r.raise_for_status()
                return r.json().get("documents", [])
        except Exception:
            return []

    # ================================================================
    # 本地回退模式
    # ================================================================

    async def _local_fallback(self, question: str) -> dict[str, Any]:
        """
        本地模式: 从 knowledge_docs/ 目录加载文档，关键词匹配后返回相关片段
        无需 AnythingLLM 运行
        """
        docs_dir = Path(__file__).resolve().parent.parent.parent.parent / "knowledge_docs"
        return _local_search(question, docs_dir)

    # ================================================================
    # 辅助
    # ================================================================

    def _headers(self) -> dict:
        h = {"Content-Type": "application/json"}
        if self.api_key:
            h["Authorization"] = f"Bearer {self.api_key}"
        return h


# ──────────────────────────────────────────────
# 本地文档搜索 (回退模式)
# ──────────────────────────────────────────────

def _local_search(question: str, docs_dir: Path) -> dict:
    """
    本地关键词匹配搜索

    将用户问题中的关键词与文档内容匹配，
    返回得分最高的相关段落作为上下文。
    """
    if not docs_dir.exists():
        return {"answer": "知识库为空，请联系管理员上传文档。", "sources": []}

    # 1. 加载所有 .md 文档
    documents: dict[str, str] = {}
    for f in docs_dir.glob("*.md"):
        documents[f.name] = f.read_text(encoding="utf-8")

    if not documents:
        return {"answer": "知识库为空。", "sources": []}

    # 2. 提取问题中的关键词
    keywords = _extract_keywords(question)

    # 3. 为每个文档打分
    scored: list[tuple[float, str, str]] = []
    for filename, content in documents.items():
        score = 0.0
        content_lower = content.lower()
        for kw in keywords:
            count = content_lower.count(kw.lower())
            if count > 0:
                score += count * 2.0
        if score > 0:
            scored.append((score, filename, content))

    scored.sort(key=lambda x: x[0], reverse=True)

    if not scored:
        return {
            "answer": "未找到相关信息。请尝试用其他关键词查询，或联系客服获取帮助。",
            "sources": [],
        }

    # 4. 提取相关段落（每个文档取最相关的段落）
    sources = []
    context_parts = []

    for _, filename, content in scored[:3]:
        # 找到包含关键词的段落
        paragraphs = content.split("\n\n")
        for para in paragraphs:
            if len(para.strip()) < 10:
                continue
            para_lower = para.lower()
            if any(kw.lower() in para_lower for kw in keywords):
                sources.append({
                    "title": filename,
                    "text": para.strip()[:500],
                })
                context_parts.append(f"[来源: {filename}]\n{para.strip()}")
                break  # 每篇文档只取最相关的段落

    # 5. 构建上下文并标注
    context = "\n\n---\n\n".join(context_parts[:3])
    source_titles = list({s["title"] for s in sources})

    # 生成回答
    answer = _build_answer_from_context(question, context, source_titles)

    return {
        "answer": answer,
        "sources": [{"title": s["title"], "text": s["text"][:300]} for s in sources],
    }


def _extract_keywords(text: str) -> list[str]:
    """从问题中提取关键词"""
    # 常见停用词
    stopwords = {
        "是什么", "怎么", "如何", "什么", "哪些", "哪个", "可以", "是否",
        "的", "吗", "呢", "吧", "啊", "请", "问", "在", "有",
        "帮我", "告诉", "解释", "说明", "介绍", "查询",
        "？", "?", "，", ",", "。", ".", "!", "！",
    }

    # 提取双字及以上词组作为关键词
    result = []
    # 按标点和大写字母边界分割
    import re
    words = re.findall(r"[一-鿿\w]+", text)
    for w in words:
        if len(w) >= 2 and w not in stopwords:
            result.append(w)

    return result if result else [text]


def _build_answer_from_context(question: str, context: str, sources: list[str]) -> str:
    """基于检索到的上下文构建回答"""
    if not context.strip():
        return f"关于「{question}」，知识库中暂无相关信息。建议联系客服获取帮助。"

    # 提取关键信息行
    lines = []
    for line in context.split("\n"):
        stripped = line.strip()
        if stripped and not stripped.startswith("[来源") and not stripped.startswith("#"):
            if any(c in stripped for c in "：:0123456789天元%折"):
                lines.append(stripped)

    if not lines:
        return f"根据知识库中的信息（来源: {', '.join(sources)}），已找到相关内容，请查看详细信息。"

    # 构建带来源标注的回答
    info = "\n".join(lines[:10])
    source_note = "、".join([s.replace(".md", "") for s in sources])
    return f"根据智汇电商{source_note}中的规定：\n\n{info}"


# ──────────────────────────────────────────────
# 全局单例
# ──────────────────────────────────────────────

_client: AnythingLLMClient | None = None


def get_anythingllm_client() -> AnythingLLMClient:
    global _client
    if _client is None:
        _client = AnythingLLMClient()
    return _client
