"""
Chart Agent — 数据可视化 Agent

职责:
    接收 SQL Agent 的结构化结果，自动判断图表类型，生成 ECharts 配置。

输入:
    SQL Agent 返回的 {columns, rows, summary}

输出:
    {chart_type, title, option} — ECharts 标准 option JSON

用法:
    from app.agents.chart_agent import ChartAgent

    agent = ChartAgent()
    result = agent.run(sql_result)
"""

from langchain_core.messages import HumanMessage, SystemMessage
from loguru import logger

from app.tools.chart_tool import get_chart_tool, detect_chart_type
from app.utils.model_manager import get_model_manager


# ──────────────────────────────────────────────
# ChartAgent
# ──────────────────────────────────────────────

class ChartAgent:
    """
    Chart Agent — 自动生成 ECharts 图表配置

    Attributes:
        name: "chart_agent"
        description: "数据可视化 — 接收数据自动生成图表"
    """

    name = "chart_agent"
    description = "数据可视化 Agent — 根据数据特征自动选择图表类型并生成 ECharts 配置"

    def __init__(self):
        self.tool = get_chart_tool()
        self._llm = None

    @property
    def llm(self):
        if self._llm is None:
            self._llm = get_model_manager().get_llm_for_agent("chart_agent")
        return self._llm

    # ================================================================
    # 核心方法
    # ================================================================

    async def run(
        self,
        data: dict,
        user_question: str = "",
        chart_type: str | None = None,
    ) -> dict:
        """
        根据数据生成图表配置

        Args:
            data:          SQL Agent 返回的 {columns, rows, summary, sql}
            user_question: 原始用户问题（用于生成标题）
            chart_type:    指定图表类型，None 则自动检测

        Returns:
            {
                "chart_type": str,      # line / bar / pie / scatter
                "title": str,           # 图表标题
                "option": dict,         # ECharts option JSON
                "data_summary": str,    # 数据摘要
                "recommendation": str,  # LLM 的图表建议
            }
        """
        columns = data.get("columns", [])
        rows = data.get("rows", [])

        logger.info(f"[ChartAgent] received {len(columns)} cols × {len(rows)} rows")

        if not columns or not rows:
            return {
                "chart_type": "",
                "title": "",
                "option": {},
                "data_summary": "无数据",
                "recommendation": "数据为空，无法生成图表",
            }

        # 1. 自动检测图表类型
        detected = detect_chart_type(columns, rows)
        final_type = chart_type or detected

        # 2. LLM 生成标题和推荐
        title = await self._generate_title(data, user_question, final_type)

        # 3. 生成 ECharts option
        result = self.tool.generate_chart(data, chart_type=final_type, title=title)

        logger.info(f"[ChartAgent] chart_type={final_type} title={title}")

        return {
            **result,
            "detected_type": detected,
            "recommendation": f"自动检测为 '{final_type}' 图表：{self._type_explain(final_type)}",
        }

    # ================================================================
    # 内部方法
    # ================================================================

    async def _generate_title(self, data: dict, question: str, chart_type: str) -> str:
        """用 LLM 生成简洁的中文图表标题"""
        columns = data.get("columns", [])
        rows_count = data.get("row_count", len(data.get("rows", [])))

        if question:
            # 从问题中提炼标题
            prompt = f"""根据以下信息生成一个简洁的图表标题（10字以内）：

用户问题：{question}
数据列：{', '.join(columns)}
数据行数：{rows_count}
图表类型：{chart_type}

只返回标题文字，不要引号或解释。"""

            try:
                messages = [SystemMessage(content="你是数据可视化专家，生成简洁的中文图表标题。"), HumanMessage(content=prompt)]
                response = await self.llm.ainvoke(messages)
                title = response.content.strip().strip('"').strip("'").strip("《》")
                if len(title) > 30:
                    title = title[:30]
                return title if title else f"数据图表 ({chart_type})"
            except Exception as e:
                logger.warning(f"标题生成失败: {e}")
                pass

        # 默认标题
        return f"数据图表 ({chart_type})"

    @staticmethod
    def _type_explain(chart_type: str) -> str:
        return {
            "line": "时间序列趋势",
            "bar": "分类数据对比",
            "pie": "比例构成分布",
            "scatter": "相关性分析",
        }.get(chart_type, chart_type)


# ──────────────────────────────────────────────
# 全局单例
# ──────────────────────────────────────────────

_chart_agent: ChartAgent | None = None


def get_chart_agent() -> ChartAgent:
    global _chart_agent
    if _chart_agent is None:
        _chart_agent = ChartAgent()
    return _chart_agent
