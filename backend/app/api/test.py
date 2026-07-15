"""
测试接口 — 验证 Agent 功能

POST /api/test/sql     → 测试 SQL Agent
POST /api/test/chart   → 测试 Chart Agent
"""

from fastapi import APIRouter
from pydantic import BaseModel

from app.agents.sql_agent import get_sql_agent
from app.agents.chart_agent import get_chart_agent
from app.agents.rag_agent import get_rag_agent
from app.agents.predict_agent import get_predict_agent
from app.agents.email_agent import get_email_agent
from app.graph.workflow import run_workflow
from app.models.response import success, error

router = APIRouter()


# ──────────────────────────────────────────────
# Models
# ──────────────────────────────────────────────

class SQLTestRequest(BaseModel):
    question: str


class ChartTestRequest(BaseModel):
    """Chart Agent 测试 — 可传入 SQL 结果直接生成图表"""
    columns: list[str]
    rows: list[list]
    question: str = ""
    chart_type: str | None = None  # 强制指定类型，不传则自动检测


# ──────────────────────────────────────────────
# SQL Agent
# ──────────────────────────────────────────────

@router.post("/test/sql")
async def test_sql_agent(body: SQLTestRequest):
    """测试 SQL Agent — 自然语言 → SQL → 执行"""
    if not body.question.strip():
        return error(code=400, message="question 不能为空")

    try:
        agent = get_sql_agent()
        result = await agent.run(body.question)
        return success(data=result)
    except Exception as e:
        return error(code=500, message=f"SQL Agent 执行失败: {str(e)}")


# ──────────────────────────────────────────────
# Chart Agent
# ──────────────────────────────────────────────

@router.post("/test/chart")
async def test_chart_agent(body: ChartTestRequest):
    """测试 Chart Agent — 数据 → ECharts 图表配置"""
    if not body.columns or not body.rows:
        return error(code=400, message="columns 和 rows 不能为空")

    try:
        data = {
            "columns": body.columns,
            "rows": body.rows,
            "row_count": len(body.rows),
        }
        agent = get_chart_agent()
        result = await agent.run(data, user_question=body.question, chart_type=body.chart_type)
        return success(data=result)
    except Exception as e:
        return error(code=500, message=f"Chart Agent 执行失败: {str(e)}")


# ──────────────────────────────────────────────
# RAG Agent
# ──────────────────────────────────────────────

class RAGTestRequest(BaseModel):
    question: str


@router.post("/test/rag")
async def test_rag_agent(body: RAGTestRequest):
    """测试 RAG Agent — 知识库问答"""
    if not body.question.strip():
        return error(code=400, message="question 不能为空")

    try:
        agent = get_rag_agent()
        result = await agent.run(body.question)
        return success(data=result)
    except Exception as e:
        return error(code=500, message=f"RAG Agent 执行失败: {str(e)}")


# ──────────────────────────────────────────────
# Prediction Agent
# ──────────────────────────────────────────────

class PredictTestRequest(BaseModel):
    data: list[dict]  # [{"ds": "2024-01-01", "y": 15000}, ...]
    periods: int = 30


@router.post("/test/predict")
async def test_predict_agent(body: PredictTestRequest):
    """测试 Prediction Agent — 时序预测"""
    if not body.data:
        return error(code=400, message="data 不能为空")

    try:
        agent = get_predict_agent()
        result = agent.run(body.data, periods=body.periods)
        return success(data=result)
    except Exception as e:
        return error(code=500, message=f"Predict Agent 执行失败: {str(e)}")


# ──────────────────────────────────────────────
# Email Agent
# ──────────────────────────────────────────────

class EmailTestRequest(BaseModel):
    to: str
    subject: str
    content: dict | str | None = None
    report_title: str = ""


@router.post("/test/email")
async def test_email_agent(body: EmailTestRequest):
    """测试 Email Agent — 发送报告邮件"""
    if not body.to.strip() or not body.subject.strip():
        return error(code=400, message="to 和 subject 不能为空")

    try:
        agent = get_email_agent()
        result = await agent.run(
            to=body.to,
            subject=body.subject,
            content=body.content,
            report_title=body.report_title,
        )
        return success(data=result)
    except Exception as e:
        return error(code=500, message=f"Email Agent 执行失败: {str(e)}")


# ──────────────────────────────────────────────
# Workflow (完整流程)
# ──────────────────────────────────────────────

class WorkflowTestRequest(BaseModel):
    question: str
    username: str = "admin"
    role: str = "ADMIN"


@router.post("/test/workflow")
async def test_workflow(body: WorkflowTestRequest):
    """测试完整多 Agent 工作流"""
    if not body.question.strip():
        return error(code=400, message="question 不能为空")

    try:
        result = await run_workflow(
            user_input=body.question,
            username=body.username,
            role=body.role,
        )
        return success(data={
            "intent": result.get("intent"),
            "final_output": result.get("final_output"),
            "final_data": result.get("final_data"),
            "execution_log": result.get("execution_log"),
            "completed": result.get("completed"),
        })
    except Exception as e:
        return error(code=500, message=f"工作流执行失败: {str(e)}")
