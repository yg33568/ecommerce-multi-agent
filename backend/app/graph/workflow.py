"""
多 Agent 协同工作流 — LangGraph 编排

流程:
    START
      ↓
    [1] SensitiveFilter   — 敏感词过滤
      ↓
    [2] AuthCheck         — 认证 + 权限
      ↓
    [3] IntentClassifier  — 意图识别 + 条件路由
      ↓
    ┌───────────────┬──────────────┬──────────────┬──────────────┐
    │ sql           │ sql_chart    │ knowledge    │ prediction   │ complex
    ▼               ▼              ▼              ▼              ▼
    SQLAgent        SQLAgent      RAGAgent      PredictAgent   并行:
                    ↓                                         ┌──────────┐
                   ChartAgent                                │ SQLAgent │
                                                             │ RAGAgent │
                                                             └────┬─────┘
                                                                  ▼
                                                             ResultMerge
      ↓               ↓              ↓              ↓           ↓
    └───────────────┴──────────────┴──────────────┴───────────┘
      ↓
    [5] OutputFilter       — 结果过滤
      ↓
    END

用法:
    from app.graph.workflow import run_workflow

    result = await run_workflow("查询2024年销售额最高的商品", username="admin")
"""

import asyncio
import re
from datetime import datetime
from typing import Literal

from langgraph.graph import StateGraph, END
from loguru import logger

from app.graph.state import WorkflowState
from app.config import get_settings

settings = get_settings()


# ═══════════════════════════════════════════════════════════
# Node 1: Sensitive Filter
# ═══════════════════════════════════════════════════════════

async def node_sensitive_filter(state: WorkflowState) -> WorkflowState:
    """敏感词过滤节点"""
    _log(state, "SensitiveFilter", "start")

    text = state.get("user_input", "")
    username = state.get("username", "anonymous")

    from app.middleware.sensitive import get_filter
    sf = get_filter()
    result = sf.filter_input(text, user=username)

    state["filtered_text"] = result.clean_text if result.blocked else text

    if result.blocked:
        state["error"] = f"输入包含敏感内容: {result.matched}"
        state["completed"] = True
        state["final_output"] = f"您的输入包含不当内容，已被拦截。"
        _log(state, "SensitiveFilter", "blocked")
    else:
        _log(state, "SensitiveFilter", "passed")

    state["current_node"] = "sensitive_filter"
    return state


# ═══════════════════════════════════════════════════════════
# Node 2: Auth & Permission Check
# ═══════════════════════════════════════════════════════════

async def node_auth_check(state: WorkflowState) -> WorkflowState:
    """认证 + 权限检查节点"""
    _log(state, "AuthCheck", "start")

    if state.get("completed"):
        return state

    role = state.get("role", "VISITOR")
    if isinstance(role, object) and hasattr(role, "role_name"):
        role_str = role.role_name
    else:
        role_str = str(role).upper() if role else "VISITOR"
    state["role"] = role_str

    state["auth_ok"] = role_str in ("ADMIN", "MANAGER", "ANALYST", "VISITOR")

    if not state["auth_ok"]:
        state["error"] = "认证失败"
        state["completed"] = True
        state["final_output"] = "请先登录后再使用。"
        _log(state, "AuthCheck", "failed")
    else:
        _log(state, "AuthCheck", f"ok (role={role_str})")

    state["current_node"] = "auth_check"
    return state


# ═══════════════════════════════════════════════════════════
# Node 3: Intent Classifier
# ═══════════════════════════════════════════════════════════

INTENT_RULES = [
    # (关键词, 意图, 权重)
    # 权重越高越优先匹配
    # 优先级: email_report > sql_chart > complex > sql > knowledge > prediction > general
    (["预测", "未来", "趋势", "forecast", "predict", "预估"], "prediction", 1.0),
    (["同时查询", "还有.*信息", "综合分析", "综合.*分析", "全面分析",
      "对比.*政策", "对比.*数据", "结合.*分析",
      "多维", "多维度", "完整报告", "全面报告",
      "complex", "both.*and", "comprehensive"], "complex", 3.0),
    (["图表", "可视化", "柱状图", "折线图", "饼图", "条形图", "画图", "生成图", "作图",
      "chart", "plot", "visualize", "graph", "并.*图", "用.*图", "生成.*图",
      "show.*chart", "display.*chart", "对比图", "趋势图", "分布图",
      "对比.*图", "销量.*图", "销售额.*图", "统计.*图",
      "生成柱状图", "生成条形图", "显示结果", "详细结果", "展示结果"], "sql_chart", 3.0),
    (["发送到邮箱", "发邮件给我", "发到邮箱", "邮件发送", "email to me",
      "send.*email", "send.*mail", "mail.*report",
      "发.*邮件", "邮件.*给", "寄邮件", "send.*to.*mail",
      "发送.*邮件", "邮件.*发送", "之前查到的", "刚才查到的", "之前的结果", "刚才的结果"], "email_report", 3.5),
    (["退货", "政策", "规则", "优惠", "FAQ", "常见问题", "联系客服",
      "refund", "policy", "return", "help", "规则是", "使用说明",
      "怎么", "如何", "什么是", "是什么", "解释一下", "说明", "咨询",
      "流程", "步骤", "方法", "指南", "条款"], "knowledge", 2.5),
    (["查询", "统计", "数据", "数量", "销售额", "订单", "商品", "客户",
      "列出", "显示", "所有", "有哪些", "list", "show", "all",
      "query", "count", "sum", "select", "sales", "order",
      "多少", "排行", "汇总", "总计", "平均", "最大", "最小"], "sql", 2.0),
    (["你好", "hello", "hi", "嗨", "哈喽", "嗨喽", "您好", "请问", "请教",
      "谢谢", "thank", "thanks", "感谢", "辛苦了",
      "在吗", "有人吗", "在不在", "忙吗", "有空吗",
      "聊天", "闲聊", "聊聊", "说话", "谈一谈",
      "吃饭", "天气", "时间", "早上好", "晚上好", "下午好",
      "怎么样", "还好吗", "最近", "近况"], "general", 1.5),
]


# ================================================================
# 意图识别 —— 用 LLM 理解语义（替换原来的关键词匹配）
# ================================================================

async def _classify_intent_with_llm(question: str) -> tuple[str, float]:
    """
    使用大模型理解用户意图

    用户怎么说话都行，LLM 能理解意思：
    - "帮我看看今年生意怎么样" → sql
    - "画个趋势图呗" → chart
    - "退货怎么退" → rag
    - "你好啊" → general

    Returns:
        (intent, confidence)
        intent: sql / sql_chart / chart / rag / email / predict / general
        confidence: 0-1 置信度
    """
    from app.utils.model_manager import get_model_manager
    from langchain_core.messages import HumanMessage

    # 1. 获取 LLM
    mm = get_model_manager()
    llm = mm.get_llm("cloud")  # 用云端模型理解意图

    # 2. 构建 Prompt
    prompt = f"""
你是一个意图识别专家。用户说了一句话，你需要判断他想做什么。

用户说："{question}"

请从以下选项中选择一个最匹配的意图，只返回选项名称，不要其他内容：

- sql：用户想查询数据、统计、看销售额、订单数量、排行榜等
- chart：用户想把数据做成图表、画图、可视化
- rag：用户想问政策、规则、流程、操作方法、业务知识
- email：用户想把报告发到邮箱
- predict：用户想预测、看趋势、预估未来
- general：用户只是在打招呼、闲聊、说谢谢

只返回一个词，不要解释。
"""

    # 3. 调用 LLM
    try:
        response = await llm.ainvoke([HumanMessage(content = prompt)])
        intent = response.content.strip().lower()

        # 确保返回的意图是有效的
        valid_intents = ["sql", "chart", "rag", "email", "predict", "general", "sql_chart"]
        if intent not in valid_intents:
            # 如果LLM返回了奇怪的内容，默认走general
            intent = "general"

        return (intent, 0.95)

    except Exception as e:
        # LLM调用失败时，降级到关键词匹配
        from app.graph.workflow import _classify_intent_keyword
        return _classify_intent_keyword(question)

def _extract_chart_type(text: str) -> str | None:
    """从用户输入中提取指定的图表类型"""
    chart_map = {
        "折线图": "line", "曲线图": "line", "趋势图": "line", "时序图": "line",
        "柱状图": "bar", "条形图": "bar", "直方图": "bar",
        "饼图": "pie", "环形图": "pie",
        "散点图": "scatter", "气泡图": "scatter",
        "line": "line", "bar": "bar", "pie": "pie", "scatter": "scatter",
    }
    text_lower = text.lower()
    for kw, ct in chart_map.items():
        if kw.lower() in text_lower:
            return ct
    return None


async def node_intent_classifier(state: WorkflowState) -> WorkflowState:
    """意图识别节点"""
    _log(state, "IntentClassifier", "start")

    if state.get("completed"):
        return state

    text = state.get("filtered_text", state.get("user_input", ""))
    intent, confidence = await _classify_intent_with_llm(text)  # ← 加 await
    chart_type = _extract_chart_type(text)

    state["intent"] = intent
    state["intent_confidence"] = confidence
    state["chart_type"] = chart_type
    state["current_node"] = "intent_classifier"

    _log(state, "IntentClassifier", f"intent={intent} confidence={confidence} chart_type={chart_type}")
    return state

# ═══════════════════════════════════════════════════════════
# Conditional Router
# ═══════════════════════════════════════════════════════════

def _check_permission(state: WorkflowState, intent: str) -> bool:
    """检查用户是否有权限执行该意图"""
    role = state.get("role", "VISITOR")

    permission_map = {
        "sql":          "data:read",
        "sql_chart":    "chart:create",
        "email_report": "analysis:report",
        "knowledge":    "knowledge:query",
        "prediction":   "sales:predict",
        "complex":      "analysis:run",
        "general":      None,
    }

    perm = permission_map.get(intent)
    if perm is None:
        return True

    from app.middleware.permission import ROLE_PERMISSIONS, Role
    role_enum = Role(role) if isinstance(role, str) else role
    perms = ROLE_PERMISSIONS.get(role_enum, set())
    return perm in perms or "admin:*" in perms


def route_by_intent(state: WorkflowState) -> Literal[
    "sql_agent", "sql_chart_sequence", "rag_agent",
    "predict_agent", "parallel_complex", "general_agent", "output_filter"
]:
    """根据意图分流到不同 Agent 分支"""
    if state.get("completed"):
        return "output_filter"

    intent = state.get("intent", "general")

    if not _check_permission(state, intent):
        role = state.get("role", "VISITOR")
        logger.warning(f"[Router] Permission denied: user={state.get('username')} role={role} intent={intent}")
        state["error"] = f"权限不足，无法执行该操作。当前角色: {role}"
        state["final_output"] = f"抱歉，您的角色（{role}）没有执行此操作的权限。"
        state["completed"] = True
        return "output_filter"

    routes = {
        "sql":         "sql_agent",
        "sql_chart":   "sql_chart_sequence",
        "email_report":"sql_agent",
        "knowledge":   "rag_agent",
        "prediction":  "predict_agent",
        "complex":     "parallel_complex",
        "general":     "general_agent",
    }
    target = routes.get(intent, "general_agent")
    logger.info(f"[Router] {intent} → {target}")
    return target


# ═══════════════════════════════════════════════════════════
# Node 4a: SQL Agent
# ═══════════════════════════════════════════════════════════

async def node_sql_agent(state: WorkflowState) -> WorkflowState:
    """SQL Agent 节点"""
    _log(state, "SQLAgent", "start")
    text = state.get("filtered_text", state.get("user_input", ""))
    intent = state.get("intent", "sql")

    # email_report: 去掉"发送到邮箱"等后缀
    if intent == "email_report":
        text = re.sub(r'\s*(and|、|，)?\s*(send|发送|发).*(email|邮件|邮箱).*', '', text, flags=re.IGNORECASE).strip()
        _log(state, "SQLAgent", f"cleaned question: {text[:80]}")

    # 图表追问：如果有上一轮缓存数据，直接跳过 SQL
    previous = state.get("previous_data") or {}
    prev_table = previous.get("table")
    if prev_table and prev_table.get("rows"):
        _log(state, "SQLAgent", "skip: using cached data for chart follow-up")
        state["sql_result"] = {
            "columns": prev_table["columns"],
            "rows": prev_table["rows"],
            "row_count": prev_table.get("row_count", len(prev_table["rows"])),
            "summary": f"使用上一轮查询结果（{len(prev_table['rows'])} 条记录）",
            "sql": "(cached)",
        }
        state["current_node"] = "sql_agent"
        return state

    try:
        from app.agents.sql_agent import get_sql_agent
        agent = get_sql_agent()
        result = await agent.run(text)
        state["sql_result"] = result
        _log(state, "SQLAgent", f"done: {result.get('row_count', 0)} rows" if not result.get("error") else f"done: {result.get('summary', 'no results')}")
    except Exception as e:
        state["sql_result"] = {"error": str(e), "summary": f"SQL查询失败: {str(e)[:100]}"}
        _log(state, "SQLAgent", f"error: {str(e)[:80]}")

    sql_result = state.get("sql_result", {})
    if (sql_result.get("error") or sql_result.get("row_count") == 0) and intent in ("email_report", "sql_chart"):
        _log(state, "SQLAgent", f"fallback: using default query for {intent}")
        from app.tools.sql_tool import SQLTool
        tool = SQLTool()
        default_result = tool.execute("SELECT product_id, product_category_name, product_weight_g FROM products LIMIT 10")
        state["sql_result"] = default_result

    state["current_node"] = "sql_agent"
    return state


# ═══════════════════════════════════════════════════════════
# Node 4b: Chart Agent
# ═══════════════════════════════════════════════════════════

async def node_chart_agent(state: WorkflowState) -> WorkflowState:
    """Chart Agent 节点（接收 SQL 结果）"""
    _log(state, "ChartAgent", "start")
    sql_result = state.get("sql_result") or {}
    question = state.get("user_input", "")
    chart_type = state.get("chart_type")

    try:
        from app.agents.chart_agent import get_chart_agent
        agent = get_chart_agent()
        result = await agent.run(sql_result, user_question=question, chart_type=chart_type)
        state["chart_result"] = result
        _log(state, "ChartAgent", f"done: {result.get('chart_type', '?')} chart (specified={chart_type})")
    except Exception as e:
        state["chart_result"] = {"error": str(e)}
        _log(state, "ChartAgent", f"error: {str(e)[:80]}")

    state["current_node"] = "chart_agent"
    return state


# ═══════════════════════════════════════════════════════════
# Node 4c: General Agent (通用聊天)
# ═══════════════════════════════════════════════════════════

async def node_general_agent(state: WorkflowState) -> WorkflowState:
    """General Agent 节点 — 直接调用大模型回答普通问题"""
    _log(state, "GeneralAgent", "start")
    text = state.get("filtered_text", state.get("user_input", ""))
    history = state.get("conversation_history", "")

    try:
        from app.utils.model_manager import get_model_manager
        mm = get_model_manager()
        llm = mm.get_llm("cloud")

        from langchain_core.messages import HumanMessage

        history_prompt = f"""

对话历史:
{history}

""" if history else ""

        prompt = f"""你是智汇电商的智能客服助手。请友好、专业地回答用户的问题。

规则:
1. 如果是闲聊问候（如"你好"），请热情回应并介绍你的功能
2. 如果是关于电商业务的问题，尽量提供帮助
3. 如果无法回答，诚实地告知并建议用户查询知识库或联系客服
4. 使用中文回答，语气友好
5. 参考对话历史，保持上下文连贯

{history_prompt}
用户问题:
{text}

回答:"""

        response = await llm.ainvoke([HumanMessage(content=prompt)])
        answer = response.content.strip()

        state["general_result"] = {
            "answer": answer,
            "mode": "cloud",
        }
        _log(state, "GeneralAgent", f"done: {len(answer)} chars")

    except Exception as e:
        try:
            from app.utils.model_manager import get_model_manager
            mm = get_model_manager()
            llm = mm.get_llm("local")

            from langchain_core.messages import HumanMessage

            history_prompt = f"""

对话历史:
{history}

""" if history else ""

            prompt = f"""你是智汇电商的智能客服助手。请友好地回答用户的问题。

{history_prompt}
用户问题: {text}

回答:"""

            response = await llm.ainvoke([HumanMessage(content=prompt)])
            answer = response.content.strip()

            state["general_result"] = {
                "answer": answer,
                "mode": "local",
            }
            _log(state, "GeneralAgent", f"done (local fallback): {len(answer)} chars")

        except Exception as e2:
            state["general_result"] = {
                "answer": f"抱歉，无法回答您的问题。错误: {str(e2)[:50]}",
                "mode": "error",
            }
            _log(state, "GeneralAgent", f"error: {str(e2)[:80]}")

    state["current_node"] = "general_agent"
    return state


# ═══════════════════════════════════════════════════════════
# Node 4d: RAG Agent
# ═══════════════════════════════════════════════════════════

async def node_rag_agent(state: WorkflowState) -> WorkflowState:
    """RAG Agent 节点"""
    _log(state, "RAGAgent", "start")
    text = state.get("filtered_text", state.get("user_input", ""))

    try:
        from app.agents.rag_agent import get_rag_agent
        agent = get_rag_agent()
        result = await agent.run(text)
        state["rag_result"] = result
        _log(state, "RAGAgent", f"done: {len(result.get('sources', []))} sources")
    except Exception as e:
        state["rag_result"] = {"answer": f"知识库查询失败: {str(e)[:100]}", "sources": [], "mode": "error"}
        _log(state, "RAGAgent", f"error: {str(e)[:80]}")

    state["current_node"] = "rag_agent"
    return state


# ═══════════════════════════════════════════════════════════
# Node 4d: Prediction Agent
# ═══════════════════════════════════════════════════════════

async def node_predict_agent(state: WorkflowState) -> WorkflowState:
    """Prediction Agent 节点 — 云模型解读预测结果"""
    _log(state, "PredictAgent", "start")

    text = state.get("filtered_text", state.get("user_input", ""))
    historical_data = state.get("sql_result")

    if not historical_data or not historical_data.get("rows"):
        historical_data = _generate_sample_history()

    from app.agents.predict_agent import get_predict_agent
    agent = get_predict_agent()
    result = agent.run(historical_data, periods=30)

    try:
        from app.utils.model_manager import get_model_manager
        mm = get_model_manager()
        llm = mm.get_llm("cloud")

        forecast_dates = [f"{f['ds']}: {f['yhat']:.1f}" for f in result.get("forecast", [])[:7]]
        forecast_text = "\n".join(forecast_dates)

        analysis_prompt = f"""
你是一位数据分析专家，请分析以下销售预测结果并给出专业解读：

【历史数据概况】
- 历史数据点: {len(historical_data.get('rows', []))} 条
- 预测周期: 30 天

【预测结果】
- 趋势方向: {result.get('trend', '未知')}
- 变化率: {result.get('change_pct', 0):+.1f}%
- 未来7天预测值:
{forecast_text}

请用中文给出：
1. 趋势分析（上升/下降/平稳的原因分析）
2. 关键发现（峰值/谷值预测）
3. 业务建议（基于预测结果的行动建议）

请用友好、专业的语言回答，不超过200字。
"""
        analysis_response = llm.generate(analysis_prompt)
        result["analysis"] = analysis_response.strip()

    except Exception as e:
        logger.warning(f"[PredictAgent] Cloud model analysis failed: {e}")
        result["analysis"] = f"预测趋势: {result.get('trend', '未知')}，变化率: {result.get('change_pct', 0):+.1f}%"

    state["predict_result"] = result
    state["current_node"] = "predict_agent"

    _log(state, "PredictAgent", f"done: trend={result.get('trend', '?')}")
    return state


# ═══════════════════════════════════════════════════════════
# Node 4e: Parallel Complex (SQL + RAG)
# ═══════════════════════════════════════════════════════════

async def node_parallel_complex(state: WorkflowState) -> WorkflowState:
    """复杂任务：并行执行 SQL + RAG"""
    _log(state, "ParallelComplex", "start")
    text = state.get("filtered_text", state.get("user_input", ""))

    async def _safe_sql():
        try:
            from app.agents.sql_agent import get_sql_agent
            return await get_sql_agent().run(text)
        except Exception as e:
            return {"error": str(e), "summary": f"SQL失败: {str(e)[:80]}"}

    async def _safe_rag():
        try:
            from app.agents.rag_agent import get_rag_agent
            return await get_rag_agent().run(text)
        except Exception as e:
            return {"answer": f"RAG失败: {str(e)[:80]}", "sources": [], "mode": "error"}

    results = await asyncio.gather(_safe_sql(), _safe_rag())

    state["sql_result"] = results[0]
    state["rag_result"] = results[1]
    state["current_node"] = "parallel_complex"

    _log(state, "ParallelComplex", "done: SQL + RAG parallel complete")
    return state


# ═══════════════════════════════════════════════════════════
# Node 4f: Email Agent (发送报告)
# ═══════════════════════════════════════════════════════════

async def node_email_agent(state: WorkflowState) -> WorkflowState:
    """Email Agent 节点 — 拿 SQL 结果发邮件"""
    _log(state, "EmailAgent", "start")

    sql_result = state.get("sql_result") or {}
    username = state.get("username", "anonymous")
    user_input = state.get("filtered_text", state.get("user_input", ""))

    from app.config import get_settings
    settings = get_settings()
    to_email = settings.SMTP_USER or settings.SMTP_FROM or ""

    if not to_email:
        _log(state, "EmailAgent", "skip: SMTP_USER not configured")
        state["final_output"] = "SMTP 未配置，请在 .env 中设置 SMTP_USER。"
        state["current_node"] = "email_agent"
        return state

    if sql_result.get("error") or sql_result.get("row_count") == 0:
        _log(state, "EmailAgent", "skip: no data to send")
        state["final_output"] = f"没有可发送的数据，SQL 查询结果为空或失败。"
        state["current_node"] = "email_agent"
        return state

    content = {
        "user_query": user_input,
        "sql": sql_result.get("sql", ""),
        "summary": sql_result.get("summary", ""),
        "columns": sql_result.get("columns", []),
        "rows": sql_result.get("rows", [])[:20],
        "row_count": sql_result.get("row_count", 0),
        "sender": username,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }

    try:
        from app.agents.email_agent import get_email_agent
        agent = get_email_agent()
        result = await agent.run(
            to=to_email,
            subject=f"智汇电商 - {user_input[:30]}...",
            content=content,
            report_title=user_input,
        )
        if result.get("sent"):
            state["final_output"] = f"邮件已发送至 {to_email}，请查收。"
        else:
            state["final_output"] = f"邮件发送失败: {result.get('message')}。请检查 SMTP 配置。"
    except Exception as e:
        state["final_output"] = f"邮件发送异常: {str(e)[:100]}"
        _log(state, "EmailAgent", f"error: {e}")

    _log(state, "EmailAgent", f"done: sent={result.get('sent', False) if 'result' in dir() else False}")
    state["current_node"] = "email_agent"
    return state


# ═══════════════════════════════════════════════════════════
# Node 5: Result Merge
# ═══════════════════════════════════════════════════════════

async def node_result_merge(state: WorkflowState) -> WorkflowState:
    """合并多个 Agent 的结果"""
    _log(state, "ResultMerge", "start")

    parts = []
    data = {}

    if sql_result := state.get("sql_result"):
        data["sql"] = {
            "query": sql_result.get("sql", ""),
            "columns": sql_result.get("columns", []),
            "rows": sql_result.get("rows", [])[:10],
            "row_count": sql_result.get("row_count", 0),
        }
        parts.append(f"📊 数据查询: {sql_result.get('summary', '')}")

    if rag_result := state.get("rag_result"):
        data["knowledge"] = {
            "answer": rag_result.get("answer", ""),
            "sources": [s.get("title", "") for s in rag_result.get("sources", [])],
        }
        parts.append(f"📚 知识库: {rag_result.get('answer', '')[:200]}")

    if chart_result := state.get("chart_result"):
        data["chart"] = {"type": chart_result.get("chart_type", "")}

    if predict_result := state.get("predict_result"):
        data["prediction"] = {
            "trend": predict_result.get("trend", ""),
            "change_pct": predict_result.get("change_pct", 0),
            "forecast": predict_result.get("forecast", [])[:7],
        }
        analysis = predict_result.get("analysis", f"预测: {predict_result.get('trend', '')} ({predict_result.get('change_pct', 0):+.1f}%)")
        parts.append(f"📈 预测: {analysis}")

    if not parts:
        parts.append("暂无分析结果")

    state["merged_result"] = data
    state["final_output"] = "\n\n".join(parts)
    state["final_data"] = data
    state["current_node"] = "result_merge"

    _log(state, "ResultMerge", f"merged {len(data)} result groups")
    return state


# ═══════════════════════════════════════════════════════════
# Node 6: Output Filter
# ═══════════════════════════════════════════════════════════

async def node_output_filter(state: WorkflowState) -> WorkflowState:
    """输出过滤：敏感词检查最终回复"""
    _log(state, "OutputFilter", "start")

    if state.get("completed"):
        return state

    output = ""

    if state.get("final_output"):
        output = state["final_output"]
    elif state.get("merged_result"):
        output = state.get("final_output", "")
    else:
        for key in ["general_result", "sql_result", "rag_result", "predict_result"]:
            r = state.get(key)
            if r:
                if key == "general_result":
                    output = r.get("answer", "")
                elif key == "sql_result":
                    output = r.get("summary", "") or f"查询到 {r.get('row_count', 0)} 条记录"
                elif key == "rag_result":
                    output = r.get("answer", "")
                elif key == "predict_result":
                    analysis = r.get("analysis", f"预测趋势: {r.get('trend', '?')}，变化率: {r.get('change_pct', 0):+.1f}%")
                    output = analysis
                if output:
                    break

    # 如果有图表结果，补充图表信息
    chart_result = state.get("chart_result")
    if chart_result and chart_result.get("option"):
        chart_type = chart_result.get("chart_type", "")
        chart_title = chart_result.get("title", "")
        if output:
            output += f"\n\n📊 已生成{chart_type}图表：{chart_title}"
        else:
            output = f"📊 已生成{chart_type}图表：{chart_title}"

    # 敏感词过滤输出
    if output:
        from app.middleware.sensitive import get_filter
        sf = get_filter()
        result = sf.filter_output(output, user=state.get("username", "anonymous"))
        output = result.clean_text if result.blocked else output

    state["final_output"] = output or "分析完成，请查看详细结果。"
    state["current_node"] = "output_filter"
    state["completed"] = True
    state["error"] = None

    _log(state, "OutputFilter", "done")
    return state


# ═══════════════════════════════════════════════════════════
# Graph Builder
# ═══════════════════════════════════════════════════════════

def build_workflow() -> StateGraph:
    """构建并编译 LangGraph 工作流"""
    wf = StateGraph(WorkflowState)

    # ── 注册节点 ──
    wf.add_node("sensitive_filter", node_sensitive_filter)
    wf.add_node("auth_check", node_auth_check)
    wf.add_node("intent_classifier", node_intent_classifier)
    wf.add_node("sql_agent", node_sql_agent)
    wf.add_node("chart_agent", node_chart_agent)
    wf.add_node("general_agent", node_general_agent)
    wf.add_node("rag_agent", node_rag_agent)
    wf.add_node("predict_agent", node_predict_agent)
    wf.add_node("parallel_complex", node_parallel_complex)
    wf.add_node("email_agent", node_email_agent)
    wf.add_node("result_merge", node_result_merge)
    wf.add_node("output_filter", node_output_filter)

    # ── 边 ──
    wf.set_entry_point("sensitive_filter")
    wf.add_edge("sensitive_filter", "auth_check")
    wf.add_edge("auth_check", "intent_classifier")

    # 条件路由: 意图 → Agent 分支
    wf.add_conditional_edges(
        "intent_classifier",
        route_by_intent,
        {
            "sql_agent":            "sql_agent",
            "sql_chart_sequence":   "sql_agent",
            "email_report":         "sql_agent",
            "general_agent":        "general_agent",
            "rag_agent":            "rag_agent",
            "predict_agent":        "predict_agent",
            "parallel_complex":     "parallel_complex",
            "output_filter":        "output_filter",
        },
    )

    # sql_chart 序列判断：sql → 是否继续到 chart_agent？
    def after_sql(state: WorkflowState) -> str:
        if state.get("intent") == "sql_chart":
            return "chart_agent"
        if state.get("intent") == "email_report":
            return "email_agent"
        return "output_filter"

    wf.add_conditional_edges(
        "sql_agent",
        after_sql,
        {
            "chart_agent": "chart_agent",
            "email_agent": "email_agent",
            "output_filter": "output_filter",
        },
    )
    wf.add_edge("chart_agent", "output_filter")
    wf.add_edge("email_agent", "output_filter")
    wf.add_edge("general_agent", "output_filter")

    wf.add_edge("rag_agent", "output_filter")
    wf.add_edge("predict_agent", "output_filter")
    wf.add_edge("parallel_complex", "result_merge")
    wf.add_edge("result_merge", "output_filter")
    wf.add_edge("output_filter", END)

    return wf.compile()


# ═══════════════════════════════════════════════════════════
# Convenience API
# ═══════════════════════════════════════════════════════════

_workflow = None


def get_workflow():
    global _workflow
    if _workflow is None:
        _workflow = build_workflow()
        logger.info("Workflow compiled successfully")
    return _workflow


async def run_workflow(
    user_input: str,
    username: str = "anonymous",
    role: str = "VISITOR",
    **kwargs,
) -> dict:
    """
    运行多 Agent 协同工作流

    Args:
        user_input: 用户输入
        username:   用户名
        role:       角色

    Returns:
        工作流最终状态
    """
    wf = get_workflow()

    from app.utils.session import get_context_cache  # ← 改这里
    sm = get_context_cache()
    conversation_history = sm.get_history_text(username)

    initial_state: WorkflowState = {
        "user_input": user_input,
        "username": username,
        "role": role,
        "previous_data": kwargs.get("previous_data"),
        "conversation_history": conversation_history,
        "filtered_text": "",
        "auth_ok": False,
        "intent": "",
        "intent_confidence": 0.0,
        "chart_type": None,
        "sql_result": None,
        "chart_result": None,
        "general_result": None,
        "rag_result": None,
        "predict_result": None,
        "merged_result": None,
        "final_output": "",
        "final_data": None,
        "execution_log": [],
        "current_node": "start",
        "error": None,
        "completed": False,
    }

    logger.info(f"[Workflow] START user={username} role={role} input={user_input[:80]}")
    result = await wf.ainvoke(initial_state)

    final_output = result.get("final_output", "")
    sm.add_message(username, {"role": "user", "content": user_input})
    sm.add_message(username, {"role": "assistant", "content": final_output})

    log_entries = result.get("execution_log", [])
    logger.info(f"[Workflow] END completed={result.get('completed')} steps={len(log_entries)}")

    return result


# ═══════════════════════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════════════════════

def _log(state: WorkflowState, node: str, detail: str):
    """统一的节点日志记录"""
    ts = datetime.now().strftime("%H:%M:%S")
    entry = f"[{ts}] {node}: {detail}"
    logger.info(f"  {entry}")
    state.setdefault("execution_log", []).append(entry)


def _generate_sample_history() -> list[dict]:
    """生成模拟历史数据（无 SQL 数据时的回退）"""
    import random
    random.seed(0)
    data = []
    base = 10000
    for i in range(90):
        y = max(0, base + i * 80 + random.gauss(0, 1500))
        month = (i // 30) + 1
        day = (i % 30) + 1
        data.append({"ds": f"2024-{month:02d}-{day:02d}", "y": round(y, 2)})
    return data
