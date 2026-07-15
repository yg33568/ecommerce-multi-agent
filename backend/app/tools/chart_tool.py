"""
图表生成工具 — 自动生成 ECharts 配置

支持的图表类型:
- line:   时间序列折线图
- bar:    分类统计柱状图
- pie:    比例饼图
- scatter: 散点图

用法:
    from app.tools.chart_tool import ChartTool

    tool = ChartTool()
    option = tool.generate_chart(data, chart_type="bar")
"""

from datetime import date, datetime
from typing import Any

from loguru import logger


# ──────────────────────────────────────────────
# 图表类型检测
# ──────────────────────────────────────────────

def _is_date_column(values: list) -> bool:
    """检测列是否包含日期类型"""
    if not values:
        return False
    sample = [v for v in values[:5] if v is not None]
    if not sample:
        return False
    for v in sample:
        if isinstance(v, (date, datetime)):
            return True
        if isinstance(v, str):
            # 尝试解析常见日期格式
            for fmt in ["%Y-%m-%d", "%Y/%m/%d", "%Y-%m", "%Y"]:
                try:
                    datetime.strptime(v, fmt)
                    return True
                except (ValueError, TypeError):
                    continue
    return False


def _is_numeric(values: list) -> bool:
    """检测列是否为数值类型"""
    if not values:
        return False
    sample = [v for v in values[:10] if v is not None]
    if not sample:
        return False
    return all(isinstance(v, (int, float)) for v in sample)


def detect_chart_type(columns: list[str], rows: list[list]) -> str:
    """
    根据数据特征自动检测最佳图表类型

    规则:
    - 含日期列 → line
    - 1个文本列 + 1个数值列 + ≤8行 → pie
    - 1个文本列 + ≥1个数值列 → bar
    - 2个数值列 → scatter
    - 默认 → bar
    """
    if not columns or not rows:
        return "bar"

    col_count = len(columns)
    col_types: list[str] = []
    col_is_num: list[bool] = []

    for i in range(col_count):
        vals = [row[i] for row in rows]
        if _is_date_column(vals):
            col_types.append("date")
            col_is_num.append(False)
        elif _is_numeric(vals):
            col_types.append("number")
            col_is_num.append(True)
        else:
            col_types.append("text")
            col_is_num.append(False)

    num_text = sum(1 for t in col_types if t == "text")
    num_num = sum(1 for t in col_types if t == "number")
    num_date = sum(1 for t in col_types if t == "date")

    # 含日期 → 折线图
    if num_date >= 1 and num_num >= 1:
        return "line"

    # 2个数值 → 散点图
    if num_text == 0 and num_num >= 2 and col_count == 2:
        return "scatter"

    # 1个维度 + 1个数值 + ≤6行 → 饼图（适合比例展示）
    if num_text == 1 and num_num == 1 and len(rows) <= 6:
        return "pie"

    # 默认 → 柱状图（分类对比）
    return "bar"


# ──────────────────────────────────────────────
# ChartTool
# ──────────────────────────────────────────────

class ChartTool:
    """
    ECharts 图表生成工具

    生成标准 ECharts option JSON，可直接用于前端渲染。
    """

    name = "chart_tool"
    description = "根据数据自动生成 ECharts 图表配置"

    # ================================================================
    # 公共 API
    # ================================================================

    def generate_chart(
        self,
        data: dict[str, Any],
        chart_type: str | None = None,
        title: str = "",
    ) -> dict[str, Any]:
        """
        生成 ECharts option 配置

        Args:
            data:       SQL Agent 返回结果，包含 columns + rows
            chart_type: 图表类型 (line/bar/pie/scatter)，None 则自动检测
            title:      图表标题

        Returns:
            ECharts option 字典 + 元信息
        """
        columns = data.get("columns", [])
        rows = data.get("rows", [])
        summary = data.get("summary", "")

        if not columns or not rows:
            return {
                "error": "数据为空，无法生成图表",
                "option": {},
            }

        # 自动检测图表类型
        if chart_type is None:
            chart_type = detect_chart_type(columns, rows)

        logger.info(f"[ChartTool] detected chart_type={chart_type}, columns={columns}")

        # 根据类型生成
        generators = {
            "line":    self._gen_line,
            "bar":     self._gen_bar,
            "pie":     self._gen_pie,
            "scatter": self._gen_scatter,
        }

        gen = generators.get(chart_type, self._gen_bar)
        option = gen(columns, rows, title)

        return {
            "chart_type": chart_type,
            "title": title,
            "data_summary": summary,
            "option": option,
        }

    def quick_chart(self, sql_result: dict, title: str = "") -> dict:
        """
        快捷入口 — SQL 结果直接生成图表

        Args:
            sql_result: SQLAgent.run() 的返回结果
            title:      图表标题

        Returns:
            {chart_type, option}
        """
        return self.generate_chart(sql_result, chart_type=None, title=title)

    # ================================================================
    # 图表生成器
    # ================================================================

    def _gen_line(self, columns: list[str], rows: list[list], title: str) -> dict:
        """生成折线图 option（时间序列）"""
        x_data = [str(row[0]) for row in rows]
        series = []
        for i in range(1, len(columns)):
            series.append({
                "name": columns[i],
                "type": "line",
                "data": [row[i] for row in rows],
                "smooth": True,
            })

        return {
            "title": {"text": title, "left": "center"},
            "tooltip": {"trigger": "axis"},
            "legend": {"data": columns[1:], "bottom": 0} if len(columns) > 2 else {},
            "xAxis": {"type": "category", "data": x_data, "axisLabel": {"rotate": 30}},
            "yAxis": {"type": "value"},
            "series": series,
            "grid": {"left": "3%", "right": "4%", "bottom": "15%", "containLabel": True},
        }

    def _gen_bar(self, columns: list[str], rows: list[list], title: str) -> dict:
        """生成柱状图 option（分类统计）"""
        x_data = [str(row[0]) for row in rows]
        series = []
        colors = ["#5470c6", "#91cc75", "#fac858", "#ee6666", "#73c0de"]
        for i in range(1, len(columns)):
            series.append({
                "name": columns[i],
                "type": "bar",
                "data": [row[i] for row in rows],
                "itemStyle": {"color": colors[(i - 1) % len(colors)]},
            })

        return {
            "title": {"text": title, "left": "center"},
            "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
            "legend": {"data": columns[1:], "bottom": 0} if len(columns) > 2 else {},
            "xAxis": {
                "type": "category",
                "data": x_data,
                "axisLabel": {"rotate": 30 if max(len(str(r[0])) for r in rows) > 8 else 0},
            },
            "yAxis": {"type": "value"},
            "series": series,
            "grid": {"left": "3%", "right": "4%", "bottom": "15%", "containLabel": True},
        }

    def _gen_pie(self, columns: list[str], rows: list[list], title: str) -> dict:
        """生成饼图 option（比例分布）"""
        pie_data = [{"name": str(row[0]), "value": row[1]} for row in rows]

        return {
            "title": {"text": title, "left": "center"},
            "tooltip": {"trigger": "item", "formatter": "{b}: {c} ({d}%)"},
            "legend": {"orient": "vertical", "left": "left"},
            "series": [{
                "name": columns[1] if len(columns) > 1 else "",
                "type": "pie",
                "radius": ["40%", "70%"],
                "center": ["50%", "55%"],
                "data": pie_data,
                "emphasis": {
                    "itemStyle": {"shadowBlur": 10, "shadowOffsetX": 0, "shadowColor": "rgba(0,0,0,0.5)"},
                },
                "label": {"formatter": "{b}\n{d}%"},
            }],
        }

    def _gen_scatter(self, columns: list[str], rows: list[list], title: str) -> dict:
        """生成散点图 option"""
        scatter_data = [[row[0], row[1]] for row in rows]

        return {
            "title": {"text": title, "left": "center"},
            "tooltip": {"trigger": "item", "formatter": f"{columns[0]}: {'{c}'}<br/>{columns[1]}: {'{c}'}"},
            "xAxis": {"name": columns[0], "type": "value"},
            "yAxis": {"name": columns[1], "type": "value"},
            "series": [{
                "type": "scatter",
                "data": scatter_data,
                "symbolSize": 10,
            }],
        }


# ──────────────────────────────────────────────
# 全局单例
# ──────────────────────────────────────────────

_chart_tool: ChartTool | None = None


def get_chart_tool() -> ChartTool:
    global _chart_tool
    if _chart_tool is None:
        _chart_tool = ChartTool()
    return _chart_tool
