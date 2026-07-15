"""
SQL 执行工具

安全策略:
- 仅允许 SELECT / PRAGMA 语句
- 禁止 DROP / DELETE / UPDATE / INSERT / ALTER / CREATE / TRUNCATE
- 自动解析并返回结构化结果

输出格式:
    {"sql": "...", "columns": [...], "rows": [[...], ...], "summary": "..."}
"""

import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from loguru import logger
from sqlalchemy import create_engine, text

from app.config import get_settings

settings = get_settings()

# ──────────────────────────────────────────────
# SQL 安全规则
# ──────────────────────────────────────────────

FORBIDDEN_KEYWORDS = [
    "DROP", "DELETE", "UPDATE", "INSERT",
    "ALTER", "CREATE", "TRUNCATE", "REPLACE",
    "GRANT", "REVOKE", "ATTACH", "DETACH",
    "BEGIN", "COMMIT", "ROLLBACK", "VACUUM",
    "REINDEX", "EXECUTE", "PREPARE",
    "LOCK", "UNLOCK", "SET", "RENAME",
    "SHOW", "DESCRIBE", "EXPLAIN ANALYZE",
]

ALLOWED_KEYWORDS = [
    "SELECT", "FROM", "WHERE", "AND", "OR", "NOT", "IN", "LIKE",
    "GROUP BY", "ORDER BY", "HAVING", "LIMIT", "OFFSET",
    "JOIN", "LEFT JOIN", "RIGHT JOIN", "INNER JOIN", "OUTER JOIN",
    "ON", "AS", "DISTINCT", "CASE", "WHEN", "THEN", "ELSE", "END",
    "UNION", "ALL", "EXISTS", "BETWEEN", "IS", "NULL", "TRUE", "FALSE",
    "WITH", "AS",
]

ALLOWED_FUNCTIONS = [
    "COUNT", "SUM", "AVG", "MIN", "MAX",
    "GROUP_CONCAT", "TOTAL", "ABS", "ROUND", "CEIL", "FLOOR",
    "COALESCE", "IFNULL", "NULLIF", "LENGTH", "CHAR_LENGTH", "TRIM",
    "UPPER", "LOWER", "SUBSTR", "REPLACE", "CONCAT",
    "DATE", "TIME", "DATETIME", "STRFTIME", "NOW", "CURRENT_DATE", "CURRENT_TIME",
    "JULIANDAY", "UNIXEPOCH", "CAST", "COLLATE",
    "YEAR", "MONTH", "DAY", "HOUR", "MINUTE", "SECOND",
]

ALLOWED_TABLES = [
    "customers", "orders", "order_items", "payments",
    "products", "sellers", "reviews", "geolocation",
    "users", "roles",
]

MAX_SQL_LENGTH = 2000
MAX_ROWS = 100


# ──────────────────────────────────────────────
# SQLTool
# ──────────────────────────────────────────────

class SQLTool:
    """
    SQL 执行工具 — 仅允许 SELECT 查询

    用法:
        tool = SQLTool()
        result = tool.execute("SELECT * FROM products LIMIT 5")
        # → {"sql": "...", "columns": [...], "rows": [...], "summary": "..."}
    """

    def __init__(self, db_url: str | None = None):
        self.db_url = db_url or settings.DATABASE_URL_SYNC
        self._resolve_path()
        self._engine = create_engine(self._db_url, echo=False)

    def _resolve_path(self):
        """处理 SQLite 相对路径 → 绝对路径；PostgreSQL 直接使用"""
        if self.db_url.startswith("sqlite"):
            parsed = urlparse(self.db_url)
            path = parsed.path.lstrip("/")
            if not Path(path).is_absolute():
                backend = Path(__file__).resolve().parent.parent
                path = str(backend / path)
            self._db_url = f"sqlite:///{path}"
        else:
            self._db_url = self.db_url

    # ================================================================
    # 安全检查
    # ================================================================

    def _validate_sql(self, sql: str) -> bool:
        """
        验证 SQL 是否安全（仅允许 SELECT）

        Returns:
            True = 安全
        Raises:
            ValueError = 包含禁止操作
        """
        if len(sql) > MAX_SQL_LENGTH:
            raise ValueError(f"SQL 语句过长（{len(sql)} > {MAX_SQL_LENGTH}）")

        normalized = re.sub(r"\s+", " ", sql.strip())

        statements = [s.strip() for s in normalized.split(";") if s.strip()]
        if not statements:
            raise ValueError("SQL 语句为空")

        if len(statements) > 5:
            raise ValueError("SQL 语句条数过多")

        for stmt in statements:
            first_word = stmt.split()[0].upper() if stmt.split() else ""

            if first_word in FORBIDDEN_KEYWORDS:
                raise ValueError(f"禁止的 SQL 操作: {first_word}。仅允许 SELECT 查询。")

            if first_word != "SELECT" and first_word != "WITH":
                raise ValueError(f"不支持的 SQL 语句类型: {first_word}。仅允许 SELECT 查询。")

            upper_stmt = stmt.upper()

            for kw in FORBIDDEN_KEYWORDS:
                if kw in upper_stmt:
                    raise ValueError(f"SQL 包含禁止操作: {kw}")

            self._validate_tables(upper_stmt)

        return True

    def _validate_tables(self, upper_stmt: str):
        """验证访问的表是否在白名单中"""
        table_pattern = re.compile(r'\b(FROM|JOIN)\s+([a-zA-Z_][a-zA-Z0-9_]*)\b', re.IGNORECASE)
        matches = table_pattern.findall(upper_stmt)

        for _, table in matches:
            if table.lower() not in [t.lower() for t in ALLOWED_TABLES]:
                raise ValueError(f"禁止访问的表: {table}。允许的表: {', '.join(ALLOWED_TABLES)}")

    # ================================================================
    # 执行
    # ================================================================

    def execute(self, sql: str) -> dict[str, Any]:
        """
        执行 SQL 查询，返回结构化结果
        支持 SQLite 和 PostgreSQL
        """
        sql = self._clean_sql(sql)
        self._validate_sql(sql)

        logger.info(f"[SQLTool] executing: {sql[:200]}")

        try:
            with self._engine.connect() as conn:
                result = conn.execute(text(sql))
                columns = list(result.keys()) if result.returns_rows else []
                rows = [list(row) for row in result.fetchall()] if result.returns_rows else []
                conn.commit()

            total_count = len(rows)
            rows = rows[:MAX_ROWS]
            row_count = len(rows)

            if total_count > MAX_ROWS:
                summary = f"查询到 {total_count} 条记录，返回前 {MAX_ROWS} 条"
            else:
                summary = f"查询到 {row_count} 条记录"

            logger.info(f"[SQLTool] result: {row_count} rows returned (total {total_count}), {len(columns)} columns")
            return {
                "sql": sql.strip(),
                "columns": columns,
                "rows": rows,
                "row_count": row_count,
                "total_count": total_count,
                "summary": summary,
            }

        except Exception as e:
            logger.error(f"[SQLTool] SQL error: {e}")
            return {
                "sql": sql.strip(),
                "columns": [],
                "rows": [],
                "row_count": 0,
                "total_count": 0,
                "summary": f"SQL 执行错误: {str(e)}",
                "error": str(e),
            }

    # ================================================================
    # 辅助
    # ================================================================

    def _clean_sql(self, sql: str) -> str:
        """清洗 LLM 输出：去除 markdown 代码块标记和多余空白"""
        # 去除 ```sql ... ``` 包裹
        sql = re.sub(r"```(?:sql)?\s*\n?", "", sql)
        sql = re.sub(r"\n?\s*```", "", sql)
        # 去除首尾空白
        sql = sql.strip()
        # 如果以 ; 结尾则去除
        sql = sql.rstrip(";")
        return sql

    def get_schema_info(self) -> str:
        """获取数据库 schema 信息（供 LLM 生成 SQL 时参考）"""
        tables = ["customers", "orders", "order_items", "payments", "products", "sellers", "reviews", "geolocation"]
        info_parts = []

        try:
            with self._engine.connect() as conn:
                for table in tables:
                    # PostgreSQL
                    if "postgresql" in self._db_url:
                        result = conn.execute(text(f"""
                            SELECT column_name, data_type
                            FROM information_schema.columns
                            WHERE table_name = '{table}'
                            ORDER BY ordinal_position
                        """))
                        cols = result.fetchall()
                        if cols:
                            col_strs = [f"  {c[0]} {c[1]}" for c in cols]
                            info_parts.append(f"TABLE {table}:\n" + "\n".join(col_strs))
                    else:
                        # SQLite fallback
                        result = conn.execute(text(f"PRAGMA table_info({table})"))
                        cols = result.fetchall()
                        if cols:
                            col_strs = [f"  {c[1]} {c[2]}" for c in cols]
                            info_parts.append(f"TABLE {table}:\n" + "\n".join(col_strs))

                    # 行数
                    try:
                        cnt = conn.execute(text(f"SELECT COUNT(*) FROM {table}")).fetchone()[0]
                        info_parts[-1] += f"\n  (rows: {cnt})"
                    except Exception:
                        pass

        except Exception as e:
            logger.error(f"Failed to get schema: {e}")

        return "\n\n".join(info_parts) if info_parts else "No tables found"


# ──────────────────────────────────────────────
# 全局单例
# ──────────────────────────────────────────────

_sql_tool: SQLTool | None = None


def get_sql_tool() -> SQLTool:
    global _sql_tool
    if _sql_tool is None:
        _sql_tool = SQLTool()
    return _sql_tool
