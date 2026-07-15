"""
SQL Agent — 自然语言转 SQL

职责:
    将用户的自然语言问题转换为 SQL，安全执行后返回结构化结果。

流程:
    用户问题 → LLM 生成 SQL → SQLTool 执行 → 返回结果

用法:
    from app.agents.sql_agent import SQLAgent

    agent = SQLAgent()
    result = await agent.run("查询2024年销售额最高的商品")
"""

from langchain_core.prompts import ChatPromptTemplate
from loguru import logger

from app.tools.sql_tool import get_sql_tool
from app.utils.model_manager import get_model_manager

# ──────────────────────────────────────────────
# SQL 生成 Prompt
# ──────────────────────────────────────────────

SQL_PROMPT = ChatPromptTemplate.from_messages([
    ("system", """你是一个 SQL 专家，负责将用户的自然语言问题转换为 PostgreSQL SQL 查询。

## 规则
1. 只生成 SELECT 语句，禁止任何修改操作（INSERT/UPDATE/DELETE/DROP）
2. 使用标准 PostgreSQL 语法
3. 如果问题涉及日期，使用 order_purchase_timestamp 字段比较
4. 默认 LIMIT 50，除非用户指定数量
5. 只返回 SQL 语句，不要任何解释或 markdown 包裹
6. 如果用户问题无法转换为 SQL，回复: CANNOT_CONVERT

## 常用列映射（中文→数据库字段）
- 地区/区域/省/城市 → customers.customer_state, customers.customer_city, sellers.seller_state
- 商品数量/产品数量 → COUNT(DISTINCT product_id)
- 销售额/收入/金额 → SUM(price), SUM(payment_value)
- 订单数 → COUNT(DISTINCT order_id)
- 用户数/客户数 → COUNT(DISTINCT customer_unique_id)
- 销量 → COUNT(order_item_id)
- 时间/日期 → order_purchase_timestamp
- 品类/类别 → product_category_name

## 常用视图（可直接查询）
- v_product_ranking: 商品销售排行榜（按品类汇总）
- v_sales_monthly: 月度销售汇总（订单数/客户数/收入/运费）
- v_order_full: 订单全景视图（订单+客户+商品+卖家+支付+评价）

## 数据库 Schema
{schema}

## 示例查询
1. 查询各地区的商品数量:
SELECT c.customer_state, COUNT(DISTINCT oi.product_id) as product_count
FROM order_items oi
JOIN orders o ON oi.order_id = o.order_id
JOIN customers c ON o.customer_id = c.customer_id
GROUP BY c.customer_state
ORDER BY product_count DESC

2. 查询各品类商品数量:
SELECT product_category_name, COUNT(*) as product_count
FROM products
GROUP BY product_category_name
ORDER BY product_count DESC

3. 查询月度销售额:
SELECT purchase_year, purchase_month, SUM(price) as total_revenue
FROM orders o
JOIN order_items oi ON o.order_id = oi.order_id
WHERE o.order_status = 'delivered'
GROUP BY purchase_year, purchase_month
ORDER BY purchase_year, purchase_month

4. 查询各地区订单数:
SELECT customer_state, COUNT(DISTINCT order_id) as order_count
FROM customers c
JOIN orders o ON c.customer_id = o.customer_id
GROUP BY customer_state
ORDER BY order_count DESC

## 重要提示
- 聚合查询使用 GROUP BY
- 排序使用 ORDER BY ... DESC 取最高/最大
- PostgreSQL LIMIT 语法: LIMIT n OFFSET m
- PostgreSQL 日期函数: DATE_TRUNC, EXTRACT, TO_CHAR
- 使用 JOIN 连接表获取关联数据
"""),
    ("human", "{question}"),
])


# ──────────────────────────────────────────────
# SQLAgent
# ──────────────────────────────────────────────

class SQLAgent:
    """
    SQL Agent — 自然语言 → SQL → 执行 → 结构化结果

    Attributes:
        name: "sql_agent"
        description: "自然语言转SQL查询"
    """

    name = "sql_agent"
    description = "自然语言转SQL查询 — 将用户问题转为SQL并执行，返回结构化结果"

    def __init__(self):
        self.tool = get_sql_tool()
        self._llm = None

    @property
    def llm(self):
        """懒加载 cloud LLM"""
        if self._llm is None:
            self._llm = get_model_manager().get_llm_for_agent("sql_agent")
        return self._llm

    # ================================================================
    # 核心方法
    # ================================================================

    async def run(self, question: str) -> dict:
        """
        执行自然语言查询

        Args:
            question: 用户自然语言问题，如 "查询销售额最高的5个商品"

        Returns:
            {
                "question": str,       # 原始问题
                "sql": str,            # 生成的 SQL
                "columns": [str],      # 列名
                "rows": [[...]],       # 数据行
                "row_count": int,      # 行数
                "summary": str,        # 人类可读总结
            }
        """
        logger.info(f"[SQLAgent] question: {question}")

        # 1. 获取 schema
        schema = self.tool.get_schema_info()
        logger.debug(f"[SQLAgent] schema loaded: {len(schema)} chars")

        # 2. LLM 生成 SQL
        sql = await self._generate_sql(question, schema)

        if sql == "CANNOT_CONVERT" or sql.startswith("CANNOT_CONVERT"):
            return {
                "question": question,
                "sql": "",
                "columns": [],
                "rows": [],
                "row_count": 0,
                "summary": "无法将问题转换为 SQL 查询，请尝试用更具体的方式描述。",
            }

        # 3. 执行 SQL
        result = self.tool.execute(sql)

        return {
            "question": question,
            **result,
        }

    # ================================================================
    # 内部方法
    # ================================================================

    async def _generate_sql(self, question: str, schema: str) -> str:
        """调用 LLM 生成 SQL"""
        messages = SQL_PROMPT.format_messages(schema=schema, question=question)
        response = await self.llm.ainvoke(messages)
        sql = response.content.strip() if hasattr(response, 'content') else str(response).strip()

        # 清洗 markdown
        import re
        sql = re.sub(r"```(?:sql)?\s*\n?", "", sql)
        sql = re.sub(r"\n?\s*```", "", sql)
        sql = sql.strip().rstrip(";")

        logger.info(f"[SQLAgent] generated SQL: {sql[:200]}")
        return sql


# ──────────────────────────────────────────────
# 全局单例
# ──────────────────────────────────────────────

_sql_agent: SQLAgent | None = None


def get_sql_agent() -> SQLAgent:
    global _sql_agent
    if _sql_agent is None:
        _sql_agent = SQLAgent()
    return _sql_agent
