"""
Email Agent — 邮件生成与发送 Agent

职责:
    根据分析报告内容自动生成邮件并发送。

使用 SMTP 协议，支持:
- 纯文本 + HTML 双格式邮件
- 自动将分析报告格式化为邮件正文
- 多人收件（逗号分隔）
- 发送状态回传

配置 (.env):
    SMTP_HOST / SMTP_PORT / SMTP_USER / SMTP_PASSWORD / SMTP_FROM

用法:
    from app.agents.email_agent import EmailAgent

    agent = EmailAgent()
    result = await agent.run(
        to="manager@company.com",
        subject="销售分析周报",
        content={"sales": 450000, "trend": "upward", ...}
    )
"""

import smtplib
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any

from loguru import logger

from app.config import get_settings

settings = get_settings()


# ──────────────────────────────────────────────
# EmailAgent
# ──────────────────────────────────────────────

class EmailAgent:
    """
    Email Agent — 报告邮件生成与发送

    支持:
    - 结构化报告 → 自动排版为 HTML 邮件
    - 纯文本内容直接发送
    - 多收件人（逗号分隔）

    Attributes:
        name: "email_agent"
        description: "邮件发送 — 根据分析结果生成邮件并发送"
    """

    name = "email_agent"
    description = "邮件发送 Agent — 自动生成报告邮件并通过 SMTP 发送"

    # ================================================================
    # 核心方法
    # ================================================================

    async def run(
        self,
        to: str,
        subject: str,
        content: str | dict[str, Any] | None = None,
        cc: str = "",
        report_title: str = "",
    ) -> dict:
        """
        生成并发送邮件

        Args:
            to:           收件人（多人用英文逗号分隔）
            subject:      邮件主题
            content:      邮件内容，支持:
                          - str: 直接作为正文
                          - dict: 自动格式化为 HTML 报告邮件
                          - None: 仅发送主题
            cc:           抄送
            report_title: 报告标题（content 为 dict 时使用）

        Returns:
            {"sent": bool, "message": str, "to": str, "subject": str, "time": str}
        """
        logger.info(f"[EmailAgent] sending to: {to}, subject: {subject}")

        # 1. 校验配置
        if not settings.SMTP_USER or not settings.SMTP_PASSWORD:
            return {
                "sent": False,
                "message": "SMTP 未配置（请在 .env 中设置 SMTP_USER / SMTP_PASSWORD）",
                "to": to,
                "subject": subject,
                "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            }

        # 2. 构建邮件
        try:
            html_body = self._build_html(content, report_title or subject)
            msg = self._create_message(to, subject, html_body, cc)
        except Exception as e:
            logger.error(f"[EmailAgent] 邮件构建失败: {e}")
            return {"sent": False, "message": f"邮件构建失败: {e}"}

        # 3. 发送
        try:
            status = await self._send(msg, to)
            logger.info(f"[EmailAgent] sent: {status['sent']} → {to}")
            return status
        except Exception as e:
            logger.error(f"[EmailAgent] 发送失败: {e}")
            return {
                "sent": False,
                "message": f"发送失败: {str(e)}",
                "to": to,
                "subject": subject,
                "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            }

    # ================================================================
    # 邮件构建
    # ================================================================

    def _create_message(self, to: str, subject: str, html: str, cc: str = "") -> MIMEMultipart:
        """构建 MIME 邮件"""
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = settings.SMTP_FROM or settings.SMTP_USER
        msg["To"] = to
        if cc:
            msg["Cc"] = cc
        msg.attach(MIMEText(html, "html", "utf-8"))
        return msg

    def _build_html(self, content: str | dict | None, title: str) -> str:
        """将内容构建为 HTML 邮件"""
        if isinstance(content, str):
            body = content.replace("\n", "<br>")
        elif isinstance(content, dict):
            body = self._dict_to_html(content)
        else:
            body = "<p>请查看附件或访问系统获取详细信息。</p>"

        return f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"></head>
<body style="font-family: 'Microsoft YaHei', Arial, sans-serif; max-width:640px; margin:0 auto; color:#333;">
<div style="background: #4a9eff; padding:28px; border-radius:8px 8px 0 0;">
  <h1 style="color:#fff; margin:0; font-size:20px;">智汇电商</h1>
  <p style="color:rgba(255,255,255,0.9); margin:8px 0 0 0;">{title}</p>
</div>
<div style="padding:24px; background:#fff; border:1px solid #e8eaed; border-top:none; border-radius:0 0 8px 8px;">
  {body}
</div>
<div style="padding:16px 24px; color:#9ca3af; font-size:12px;">
  <p>此邮件由智汇电商多智能体系统自动生成 · {datetime.now().strftime('%Y-%m-%d %H:%M')}</p>
</div>
</body>
</html>"""

    def _dict_to_html(self, data: dict, level: int = 0) -> str:
        """将 dict/结构化报告转为 HTML 表格和列表"""
        parts = []

        for key, value in data.items():
            label = self._label(key)

            if key == "user_query":
                parts.append(f'<div style="background:#f8fbff;padding:12px;border-radius:6px;margin-bottom:16px;">')
                parts.append(f'<p style="color:#6b7280;font-size:12px;margin:0 0 4px;">用户查询</p>')
                parts.append(f'<p style="color:#1f2937;font-weight:500;margin:0;">{value}</p>')
                parts.append(f'</div>')

            elif key == "sql":
                parts.append(f'<div style="background:#f3f4f6;padding:12px;border-radius:6px;margin-bottom:16px;overflow-x:auto;">')
                parts.append(f'<p style="color:#6b7280;font-size:12px;margin:0 0 4px;">SQL 查询</p>')
                parts.append(f'<code style="font-size:12px;color:#374151;">{value}</code>')
                parts.append(f'</div>')

            elif isinstance(value, dict):
                parts.append(f'<h3 style="color:#4a9eff;margin:16px 0 8px;font-size:15px;">{label}</h3>')
                parts.append(self._dict_to_html(value, level + 1))

            elif isinstance(value, list) and len(value) > 0 and isinstance(value[0], dict):
                parts.append(f'<h3 style="color:#4a9eff;margin:16px 0 8px;font-size:15px;">{label}</h3>')
                parts.append(self._list_to_table(value))

            elif key == "columns":
                if value:
                    cols_str = ", ".join(value)
                    parts.append(f'<div style="margin-bottom:8px;">')
                    parts.append(f'<p style="color:#6b7280;font-size:13px;margin:0 0 4px;"><strong>{label}:</strong></p>')
                    parts.append(f'<p style="color:#374151;font-size:13px;margin:0;">{cols_str}</p>')
                    parts.append(f'</div>')

            elif isinstance(value, list):
                items = "".join(f"<li style='padding:2px 0;color:#374151;'>{self._format_value(v)}</li>" for v in value[:20])
                parts.append(f"<div style='margin-bottom:8px;'><p style='color:#6b7280;font-size:13px;margin:0 0 4px;'><strong>{label}:</strong></p><ul style='margin:0;padding-left:20px;'>{items}</ul></div>")

            else:
                v_str = self._format_value(value)
                parts.append(
                    f'<div style="display:flex;padding:6px 0;border-bottom:1px solid #f1f3f5;">'
                    f'<span style="color:#9ca3af;width:100px;flex-shrink:0;font-size:13px;">{label}</span>'
                    f'<span style="font-weight:500;color:#374151;font-size:13px;">{v_str}</span>'
                    f'</div>'
                )

        return "\n".join(parts)

    def _list_to_table(self, rows: list[dict]) -> str:
        """将 dict 列表转为 HTML 表格"""
        if not rows:
            return ""
        cols = list(rows[0].keys())
        header = "".join(f"<th style='padding:8px 12px;border-bottom:2px solid #667eea;text-align:left;'>{self._label(c)}</th>" for c in cols)
        body_rows = []
        for row in rows[:20]:
            cells = "".join(f"<td style='padding:8px 12px;border-bottom:1px solid #f0f0f0;'>{self._format_value(row.get(c, ''))}</td>" for c in cols)
            body_rows.append(f"<tr>{cells}</tr>")
        return f"<table style='width:100%;border-collapse:collapse;margin:8px 0;'><thead><tr>{header}</tr></thead><tbody>{''.join(body_rows)}</tbody></table>"

    # ================================================================
    # SMTP 发送
    # ================================================================

    async def _send(self, msg: MIMEMultipart, to: str) -> dict:
        """通过 SMTP 发送邮件（同步调用在线程池中执行）"""
        import asyncio
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._send_sync, msg, to)

    def _send_sync(self, msg: MIMEMultipart, to: str) -> dict:
        """同步 SMTP 发送"""
        recipients = [r.strip() for r in to.split(",") if r.strip()]

        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=30) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.sendmail(settings.SMTP_FROM or settings.SMTP_USER, recipients, msg.as_string())

        return {
            "sent": True,
            "message": f"邮件已发送至 {len(recipients)} 位收件人",
            "to": to,
            "subject": msg["Subject"],
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }

    # ================================================================
    # 辅助
    # ================================================================

    def _label(self, key: str) -> str:
        """英文字段 → 中文标签"""
        labels = {
            "sales": "销售额", "revenue": "收入", "orders": "订单量",
            "trend": "趋势", "forecast": "预测", "peak": "峰值",
            "top_products": "热销商品", "top_regions": "热销区域",
            "summary": "摘要", "recommendation": "建议",
            "change_pct": "变化率", "chart_type": "图表类型",
            "sql": "SQL", "row_count": "记录数", "columns": "列",
            "title": "标题", "status": "状态", "category": "类别",
            "name": "名称", "price": "单价", "quantity": "数量",
            "region": "区域", "date": "日期",
        }
        return labels.get(key, key)

    def _format_value(self, value: Any) -> str:
        if isinstance(value, float):
            if abs(value) >= 10000:
                return f"{value:,.0f}"
            elif abs(value) >= 1:
                return f"{value:,.1f}"
            return f"{value:.2f}"
        if value is None:
            return "-"
        return str(value)


# ──────────────────────────────────────────────
# 全局单例
# ──────────────────────────────────────────────

_email_agent: EmailAgent | None = None


def get_email_agent() -> EmailAgent:
    global _email_agent
    if _email_agent is None:
        _email_agent = EmailAgent()
    return _email_agent
