"""
文件解析工具

支持格式:
- PDF  (.pdf)  → 提取文本 + 页数
- Excel (.xlsx) → 提取所有 Sheet 数据
- CSV  (.csv)   → 读取表格数据

用法:
    from app.tools.file_tool import FileTool

    tool = FileTool()
    result = tool.parse(file_path)
    # → {"filename": "...", "type": "pdf", "pages": N, "text": "...", "summary": {...}}
"""

import csv
import io
from pathlib import Path
from typing import Any

from loguru import logger


class FileTool:
    """文件解析工具 — PDF / Excel / CSV"""

    ALLOWED_TYPES = {".pdf", ".xlsx", ".xls", ".csv"}
    MAX_FILE_SIZE = 20 * 1024 * 1024  # 20MB

    # ================================================================
    # 公共 API
    # ================================================================

    def parse(self, file_path: str | Path) -> dict[str, Any]:
        """
        解析文件并返回结构化数据

        Returns:
            {
                "filename": str,
                "type": "pdf"|"excel"|"csv",
                "file_size_kb": float,
                "text": str (全文),
                "structure": dict (类型特化结构),
                "statistics": dict,
            }
        """
        path = Path(file_path).resolve()
        if not path.exists():
            return {"error": f"文件不存在: {path.name}"}

        suffix = path.suffix.lower()
        if suffix not in self.ALLOWED_TYPES:
            return {"error": f"不支持的文件类型: {suffix}。支持: {', '.join(self.ALLOWED_TYPES)}"}

        if path.stat().st_size > self.MAX_FILE_SIZE:
            return {"error": f"文件过大，最大支持 {self.MAX_FILE_SIZE // 1024 // 1024}MB"}

        logger.info(f"[FileTool] parsing: {path.name} ({suffix})")

        parsers = {
            ".pdf":  self._parse_pdf,
            ".xlsx": self._parse_excel,
            ".xls":  self._parse_excel,
            ".csv":  self._parse_csv,
        }

        result = parsers[suffix](path)
        result["filename"] = path.name
        result["type"] = self._file_type(suffix)
        result["file_size_kb"] = round(path.stat().st_size / 1024, 1)

        logger.info(f"[FileTool] done: {path.name} → {len(result.get('text', ''))} chars")
        return result

    # ================================================================
    # 解析器
    # ================================================================

    def _parse_pdf(self, path: Path) -> dict:
        """解析 PDF 文件"""
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        pages = len(reader.pages)
        texts = []

        for i, page in enumerate(reader.pages):
            t = page.extract_text()
            if t:
                texts.append(f"[第{i+1}页]\n{t}")

        full_text = "\n\n".join(texts)

        return {
            "text": full_text,
            "structure": {
                "pages": pages,
                "has_text": len(full_text) > 0,
            },
            "statistics": {
                "pages": pages,
                "chars": len(full_text),
                "lines": full_text.count("\n"),
                "estimated_words": len(full_text.split()),
            },
        }

    def _parse_excel(self, path: Path) -> dict:
        """解析 Excel 文件"""
        import pandas as pd

        xls = pd.ExcelFile(str(path))
        sheets = {}

        for sheet_name in xls.sheet_names:
            df = pd.read_excel(xls, sheet_name=sheet_name)
            # 限制每 sheet 最多 500 行用于展示
            rows = df.head(500).fillna("").values.tolist()
            columns = df.columns.tolist()
            sheets[sheet_name] = {
                "columns": columns,
                "rows": rows,
                "row_count": len(df),
                "col_count": len(columns),
            }

        # 构建文本表示
        text_parts = []
        for name, data in sheets.items():
            text_parts.append(f"【Sheet: {name}】({data['row_count']} rows × {data['col_count']} cols)")
            text_parts.append(" | ".join(str(c) for c in data["columns"]))
            for row in data["rows"][:50]:
                text_parts.append(" | ".join(str(v) for v in row))
            text_parts.append("")

        return {
            "text": "\n".join(text_parts),
            "structure": {
                "sheets": list(xls.sheet_names),
                "sheet_count": len(xls.sheet_names),
                "details": sheets,
            },
            "statistics": {
                "sheets": len(xls.sheet_names),
                "total_rows": sum(d["row_count"] for d in sheets.values()),
                "total_cols": sum(d["col_count"] for d in sheets.values()),
            },
        }

    def _parse_csv(self, path: Path) -> dict:
        """解析 CSV 文件"""
        import pandas as pd

        df = pd.read_csv(str(path))
        columns = df.columns.tolist()
        rows = df.head(500).fillna("").values.tolist()

        # 构建文本表示
        text_parts = [f"CSV: {len(df)} rows × {len(columns)} cols"]
        text_parts.append(" | ".join(str(c) for c in columns))
        for row in rows[:50]:
            text_parts.append(" | ".join(str(v) for v in row))

        return {
            "text": "\n".join(text_parts),
            "structure": {
                "columns": columns,
                "rows": rows,
                "row_count": len(df),
                "col_count": len(columns),
            },
            "statistics": {
                "rows": len(df),
                "cols": len(columns),
                "null_count": int(df.isnull().sum().sum()) if hasattr(df, 'isnull') else 0,
            },
        }

    # ================================================================
    # 辅助
    # ================================================================

    def _file_type(self, suffix: str) -> str:
        return {
            ".pdf": "pdf",
            ".xlsx": "excel",
            ".xls": "excel",
            ".csv": "csv",
        }.get(suffix, "unknown")

    def get_preview(self, file_path: str | Path, max_chars: int = 500) -> str:
        """获取文件内容预览"""
        result = self.parse(file_path)
        text = result.get("text", "")
        return text[:max_chars] + ("..." if len(text) > max_chars else "")


# ──────────────────────────────────────────────
# 全局单例
# ──────────────────────────────────────────────

_file_tool: FileTool | None = None


def get_file_tool() -> FileTool:
    global _file_tool
    if _file_tool is None:
        _file_tool = FileTool()
    return _file_tool
