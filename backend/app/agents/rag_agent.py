"""
RAG Agent — 知识库问答 Agent

职责:
    基于 AnythingLLM + Ollama 的知识库检索增强生成问答。

流程:
    用户问题 → AnythingLLM 检索相关文档 → Ollama qwen2:7b 生成回答

    如果 AnythingLLM 不可达，自动回退到本地文档关键词匹配模式。

输入:
    用户自然语言问题

输出:
    {"answer": str, "sources": [{"title": str, "text": str}, ...]}

用法:
    from app.agents.rag_agent import RAGAgent

    agent = RAGAgent()
    result = await agent.run("手机退货规则是什么？")
"""

from loguru import logger

from app.utils.anythingllm_client import AnythingLLMClient, get_anythingllm_client, _local_search
from app.utils.model_manager import get_model_manager


# ──────────────────────────────────────────────
# RAGAgent
# ──────────────────────────────────────────────

class RAGAgent:
    """
    RAG Agent — 基于知识库的智能问答

    使用 AnythingLLM 管理知识库，Ollama qwen2:7b 生成答案。
    AnythingLLM 不可达时自动回退到本地模式。

    Attributes:
        name: "rag_agent"
        description: "知识库问答 — 基于企业文档的智能问答"
    """

    name = "rag_agent"
    description = "知识库问答 Agent — 检索企业文档并生成回答"

    def __init__(self):
        self._llm = None
        self._client: AnythingLLMClient | None = None

    @property
    def llm(self):
        if self._llm is None:
            self._llm = get_model_manager().get_llm_for_agent("rag_agent")
        return self._llm

    @property
    def client(self) -> AnythingLLMClient:
        if self._client is None:
            self._client = get_anythingllm_client()
        return self._client

    # ================================================================
    # 核心方法
    # ================================================================

    async def run(self, question: str) -> dict:
        """
        执行 RAG 问答

        Args:
            question: 用户问题

        Returns:
            {"answer": str, "sources": [{"title": str, "text": str}, ...], "mode": str}
        """
        logger.info(f"[RAGAgent] question: {question}")

        # 1. AnythingLLM 检索（或本地回退）
        retrieval = await self.client.chat(question)

        # 2. 用 Ollama 基于检索结果生成最终答案
        answer = await self._generate_answer(
            question=question,
            context=retrieval.get("answer", ""),
            sources=retrieval.get("sources", []),
        )

        return {
            "answer": answer,
            "sources": retrieval.get("sources", []),
            "mode": "anythingllm" if await self.client.is_available() else "local",
        }

    # ================================================================
    # 内部
    # ================================================================

    async def _generate_answer(
        self,
        question: str,
        context: str,
        sources: list[dict],
    ) -> str:
        """用本地 Ollama 基于检索上下文生成精炼回答"""
        if not context or not context.strip():
            return await self._chat_fallback(question)

        # 构建 prompt
        source_texts = []
        for s in sources:
            source_texts.append(f"【来源: {s.get('title', '未知')}】\n{s.get('text', '')}")

        sources_str = "\n\n".join(source_texts[:3]) if source_texts else context

        prompt = f"""你是一个专业的电商客服助手。请根据以下知识库内容回答用户的问题。

## 规则
1. 只基于提供的知识库内容回答，不要编造信息
2. 如果知识库中没有明确答案，请诚实告知
3. 回答要简洁、准确、结构化
4. 涉及数字、日期、政策条款时要引用原始内容
5. 使用中文回答

## 知识库内容
{sources_str}

## 用户问题
{question}

## 回答
"""

        try:
            from langchain_core.messages import HumanMessage

            response = await self.llm.ainvoke([HumanMessage(content=prompt)])
            answer = response.content.strip()
            logger.info(f"[RAGAgent] generated answer: {len(answer)} chars")
            return answer

        except Exception as e:
            logger.warning(f"[RAGAgent] Ollama 调用失败，使用检索原始结果: {e}")
            return context

    async def _chat_fallback(self, question: str) -> str:
        """当知识库没有相关信息时，回退到通用聊天模式"""
        logger.info(f"[RAGAgent] fallback to general chat: {question}")

        prompt = f"""你是智汇电商的智能客服助手。请友好地回答用户的问题。

用户问题: {question}

回答:"""

        try:
            from langchain_core.messages import HumanMessage
            response = await self.llm.ainvoke([HumanMessage(content=prompt)])
            return response.content.strip()
        except Exception as e:
            logger.warning(f"[RAGAgent] fallback chat failed: {e}")
            return f"抱歉，无法回答您的问题。错误: {str(e)[:50]}"


# ──────────────────────────────────────────────
# 全局单例
# ──────────────────────────────────────────────

_rag_agent: RAGAgent | None = None


def get_rag_agent() -> RAGAgent:
    global _rag_agent
    if _rag_agent is None:
        _rag_agent = RAGAgent()
    return _rag_agent
