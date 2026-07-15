# """
# 统一聊天接口 — 整合所有 Agent
#
# POST /api/chat          — 智能问答（自动路由到对应 Agent）
# POST /api/send-email    — 发送报告邮件
# GET  /api/agents/status — Agent 状态查询
# """
#
# from fastapi import APIRouter, Depends
# from pydantic import BaseModel
# from loguru import logger
#
# from app.graph.workflow import run_workflow
# from app.middleware.auth import get_optional_user
# from app.models.user import User
# from app.models.response import success, error
#
# router = APIRouter()
#
#
# # ──────────────────────────────────────────────
# # Models
# # ──────────────────────────────────────────────
#
# class ChatRequest(BaseModel):
#     message: str
#
#
# class ChatResponse(BaseModel):
#     answer: str = ""
#     table: dict | None = None
#     chart: dict | None = None
#     sources: list[dict] | None = None
#
#
# class SendEmailRequest(BaseModel):
#     to: str
#     subject: str
#     content: dict | str | None = None
#
#
# # ──────────────────────────────────────────────
# # POST /api/chat — 统一智能问答入口
# # ──────────────────────────────────────────────
#
# @router.post("/chat")
# async def chat(
#     body: ChatRequest,
#     current_user: User | None = Depends(get_optional_user),
# ):
#     """
#     统一智能问答
#
#     自动意图识别 → 路由到对应 Agent → 聚合结果
#
#     请求: { "message": "查询各区域销售额" }
#     返回: { "answer": "...", "table": {...}, "chart": {...}, "sources": [...] }
#     """
#     if not body.message.strip():
#         return error(code=400, message="message 不能为空")
#
#     username = current_user.username if current_user else "anonymous"
#     role = current_user.role if current_user else "VISITOR"
#
#     logger.info(f"[Chat] user={username} role={role} msg={body.message[:60]}")
#
#     # 图表/邮件追问：携带上一轮的数据
#     from app.utils.session import get_last_result
#     extra_context = {}
#     last = get_last_result(username)
#     if last and (_is_chart_followup(body.message) or _is_email_followup(body.message)):
#         extra_context["previous_data"] = last
#         if _is_chart_followup(body.message):
#             logger.info(f"[Chat] using cached data for chart follow-up")
#         else:
#             logger.info(f"[Chat] using cached data for email follow-up")
#
#     # 走 LangGraph 工作流
#     try:
#         wf_result = await run_workflow(
#             user_input=body.message,
#             username=username,
#             role=role,
#             **extra_context,
#         )
#     except Exception as e:
#         logger.error(f"[Chat] workflow error: {e}")
#         return error(code=500, message=f"处理失败: {str(e)}")
#
#     # 缓存本次结果（若有表格数据）
#     result_table = _build_table(wf_result)
#     if result_table and result_table.get("rows"):
#         from app.utils.session import save_last_result
#         save_last_result(username, {"table": result_table})
#
#     # 构建统一响应
#     response = ChatResponse(
#         answer=wf_result.get("final_output", ""),
#         table=result_table,
#         chart=_build_chart(wf_result),
#         sources=_build_sources(wf_result),
#     )
#
#     return success(data=response.model_dump())
#
#
# # ──────────────────────────────────────────────
# # POST /api/send-email — 发送报告邮件
# # ──────────────────────────────────────────────
#
# @router.post("/send-email")
# async def send_email(
#     body: SendEmailRequest,
#     current_user: User | None = Depends(get_optional_user),
# ):
#     """发送分析报告邮件"""
#     if not body.to.strip() or not body.subject.strip():
#         return error(code=400, message="to 和 subject 不能为空")
#
#     from app.agents.email_agent import get_email_agent
#     agent = get_email_agent()
#     result = await agent.run(
#         to=body.to,
#         subject=body.subject,
#         content=body.content,
#     )
#     return success(data=result)
#
#
# # ──────────────────────────────────────────────
# # GET /api/agents/status — Agent 状态
# # ──────────────────────────────────────────────
#
# @router.get("/agents/status")
# async def agents_status():
#     """查询所有 Agent 和系统组件状态"""
#     from app.utils.model_manager import get_model_manager
#
#     mm = get_model_manager()
#     model_status = mm.status()
#
#     # Agent 状态
#     agents = {
#         "sql_agent":        {"ready": True, "model": "cloud (qwen-max)"},
#         "chart_agent":      {"ready": True, "model": "cloud (qwen-max)"},
#         "rag_agent":        {"ready": True, "model": "local (qwen2:7b)"},
#         "file_agent":       {"ready": True, "model": "cloud (qwen-max)"},
#         "predict_agent":    {"ready": True, "model": "prophet"},
#         "email_agent":      {"ready": True, "model": "smtp"},
#     }
#
#     from app.config import get_settings
#     settings = get_settings()
#     db_type = "postgresql" if "postgresql" in settings.DATABASE_URL else "sqlite"
#
#     # 基础设施状态
#     infra = {
#         "database":     {"ready": True, "type": db_type},
#         "sensitive_filter": {"ready": True, "words_loaded": _count_sensitive_words()},
#         "graph_workflow":   {"ready": True, "agents": 6},
#     }
#
#     # LLM 状态
#     llm = {
#         "cloud_model": model_status.get("cloud", {}),
#         "local_model": model_status.get("local", {}),
#     }
#
#     return success(data={
#         "agents": agents,
#         "infrastructure": infra,
#         "llm": llm,
#         "total_agents": 6,
#     })
#
#
# # ──────────────────────────────────────────────
# # 辅助函数
# # ──────────────────────────────────────────────
#
# def _is_chart_followup(msg: str) -> bool:
#     """检测是否是图表追问（"把他们做成图表""画个图"等）"""
#     keywords = [
#         "做成图", "画个图", "画图", "图表给我", "可视化", "生成图", "做图",
#         "来个图", "柱状图", "折线图", "饼图", "给我图", "做成图表", "条形图",
#         "显示结果", "详细结果", "展示结果", "结果图", "结果展示",
#         "chart", "graph", "plot", "visualize"
#     ]
#     return any(k in msg for k in keywords)
#
# def _is_email_followup(msg: str) -> bool:
#     """检测是否是邮件发送追问（"发送到邮箱""发到邮箱"等）"""
#     keywords = [
#         "发送到邮箱", "发到邮箱", "发邮件", "邮件发送", "寄邮件",
#         "send email", "send mail", "email to me",
#         "之前查到的", "刚才查到的", "之前的结果", "刚才的结果"
#     ]
#     return any(k in msg for k in keywords)
#
#
# def _build_table(wf_result: dict) -> dict | None:
#     """从工作流结果提取表格数据"""
#     sql = wf_result.get("sql_result") or {}
#     if sql.get("rows") and sql.get("columns"):
#         return {
#             "columns": sql["columns"],
#             "rows": sql["rows"][:20],
#             "row_count": sql.get("row_count", len(sql.get("rows", []))),
#             "sql": sql.get("sql", ""),
#         }
#     return None
#
#
# def _build_chart(wf_result: dict) -> dict | None:
#     """从工作流结果提取图表配置"""
#     chart = wf_result.get("chart_result") or {}
#     if chart.get("option"):
#         return {
#             "type": chart.get("chart_type", ""),
#             "title": chart.get("title", ""),
#             "option": chart["option"],
#         }
#     return None
#
#
# def _build_sources(wf_result: dict) -> list[dict] | None:
#     """从工作流结果提取来源"""
#     rag = wf_result.get("rag_result") or {}
#     sources = rag.get("sources", [])
#     if sources:
#         return [{"title": s.get("title", ""), "text": s.get("text", "")[:200]} for s in sources[:5]]
#     return None
#
#
# def _count_sensitive_words() -> int:
#     try:
#         from app.middleware.sensitive import get_filter
#         return get_filter().get_stats().get("words_loaded", 0)
#     except Exception:
#         return 0
"""
统一聊天接口 —— 支持多轮对话和追问
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from loguru import logger

from app.middleware.auth import get_optional_user
from app.models.user import User
from app.models.response import success, error
from app.graph.workflow import run_workflow
from app.utils.session import get_context, save_context, has_context
from app.agents.email_agent import settings

router = APIRouter()


# ================================================================
# 请求模型
# ================================================================

class ChatRequest(BaseModel):
    message: str


# ================================================================
# 追问检测（判断用户是不是在追问）
# ================================================================

def is_chart_followup(text: str) -> bool:
    """检测是否是图表追问"""
    keywords = ["画图", "图表", "做成图", "可视化", "柱状图", "折线图", "饼图", "显示图", "给我图", "画个图"]
    return any(kw in text for kw in keywords)


def is_email_followup(text: str) -> bool:
    """检测是否是邮件追问"""
    keywords = ["发邮件", "发送到邮箱", "发到邮箱", "邮件", "email", "发我邮箱", "寄邮件","邮箱"]
    return any(kw in text for kw in keywords)


def is_predict_followup(text: str) -> bool:
    """检测是否是预测追问"""
    keywords = ["预测", "趋势", "未来", "预估", "forecast"]
    return any(kw in text for kw in keywords)


# ================================================================
# 核心聊天接口
# ================================================================

@router.post("/chat")
async def chat(
        body: ChatRequest,
        current_user: User | None = Depends(get_optional_user),
):
    """
    统一聊天入口

    流程：
    1. 如果是追问（画图/发邮件），从缓存取上一轮数据
    2. 如果是新问题，走完整工作流
    """
    username = current_user.username if current_user else "anonymous"
    question = body.message.strip()

    if not question:
        return error(code = 400, message = "消息不能为空")

    logger.info(f"[Chat] user={username} question={question[:50]}")

    # ============================================================
    # 情况1：图表追问 —— 从缓存取数据，直接画图
    # ============================================================
    if is_chart_followup(question):
        cached = get_context(username)

        if not cached:
            return error(
                code = 400,
                message = "没有找到之前的查询数据。请先查询数据，再让我画图。"
            )

        logger.info(f"[Chat] 图表追问，使用缓存数据")

        # 提取用户指定的图表类型
        chart_type = extract_chart_type(question)

        from app.agents.chart_agent import ChartAgent
        agent = ChartAgent()
        result = await agent.run(
            data = cached,
            user_question = question,
            chart_type = chart_type  # 传入用户指定的类型
        )

        return success(data = {
            "answer":f"已根据您之前的查询结果生成{chart_type or '自动选择'}图表",
            "table":cached,
            "chart":result,
            "type":"chart"
        })


    # ============================================================
    # 情况2：邮件追问 —— 从缓存取数据，直接发邮件
    # ============================================================
    if is_email_followup(question):
        cached = get_context(username)
        if not cached:
            return error(code = 400, message = "没有找到之前的查询数据。请先查询数据，再让我发邮件。")

        from app.agents.email_agent import EmailAgent
        agent = EmailAgent()

        # 提取收件人邮箱
        import re
        email_match = re.search(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', question)
        to_email = email_match.group(0) if email_match else settings.SMTP_USER

        # 构建邮件内容（包含表格数据）
        content = cached.get("rows", [])
        columns = cached.get("columns", [])

        # 生成HTML表格
        html_table = "<table border='1'><tr>" + "".join(f"<th>{c}</th>" for c in columns) + "</tr>"
        for row in content[:20]:
            html_table += "<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>"
        html_table += "</table>"

        result = await agent.run(
            to = to_email,
            subject = f"智汇电商报告 - {question[:30]}",
            content = html_table
        )

        if result.get("sent"):
            return success(data = {
                "answer":f"✅ 邮件已发送至 {to_email}，请查收。",
                "type":"email"
            })
        else:
            return error(code = 500, message = result.get("message", "邮件发送失败"))

    # ============================================================
    # 情况3：预测追问 —— 从缓存取数据，直接预测
    # ============================================================
    if is_predict_followup(question):
        cached = get_context(username)

        if not cached:
            return error(
                code = 400,
                message = "没有找到之前的查询数据。请先查询数据，再让我预测。"
            )

        logger.info(f"[Chat] 预测追问，使用缓存数据")

        from app.agents.predict_agent import PredictAgent
        agent = PredictAgent()
        result = agent.run(cached, periods = 30)

        return success(data = {
            "answer":f"预测完成，趋势: {result.get('trend', '未知')}",
            "predict":result,
            "type":"predict"
        })

    # ============================================================
    # 情况4：新问题 —— 走完整工作流
    # ============================================================
    try:
        wf_result = await run_workflow(
            user_input = question,
            username = username,
            role = current_user.role if current_user else "VISITOR"
        )

        # 如果有SQL查询结果，保存到上下文（供追问使用）
        if wf_result.get("sql_result") and wf_result["sql_result"].get("rows"):
            save_context(username, wf_result["sql_result"])
            logger.info(f"[Chat] 已保存上下文数据")

        # 构建响应
        response_data = {
            "answer":wf_result.get("final_output", ""),
            "type":wf_result.get("intent", "unknown")
        }

        # 如果有表格数据
        if wf_result.get("sql_result"):
            sql_result = wf_result["sql_result"]
            response_data["table"] = {
                "columns":sql_result.get("columns", []),
                "rows":sql_result.get("rows", [])[:20],
                "row_count":sql_result.get("row_count", 0)
            }

        # 如果有图表数据
        if wf_result.get("chart_result"):
            response_data["chart"] = wf_result["chart_result"]

        # 如果有RAG结果
        if wf_result.get("rag_result"):
            response_data["rag"] = {
                "answer":wf_result["rag_result"].get("answer", ""),
                "sources":wf_result["rag_result"].get("sources", [])
            }

        return success(data = response_data)

    except Exception as e:
        logger.error(f"[Chat] 错误: {e}")
        return error(code = 500, message = f"处理失败: {str(e)}")
def extract_chart_type(text: str) -> str | None:
    """从用户问题中提取指定的图表类型"""
    if "柱状图" in text or "条形图" in text:
        return "bar"
    if "饼图" in text or "环形图" in text:
        return "pie"
    if "折线图" in text or "趋势图" in text:
        return "line"
    if "散点图" in text:
        return "scatter"
    return None  # 用户没指定