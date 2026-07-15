
# 智汇电商 - 基于RAG增强的多智能体协同决策系统

## 项目概述

智汇电商是一个基于 **RAG（检索增强生成）** 增强的**多智能体协同决策系统**，专为电商场景设计。系统集成了多个专业化AI Agent，通过 LangGraph 编排协同工作流，为电商运营提供智能决策支持。

## 技术架构

### 后端
- **Web框架**: FastAPI
- **AI编排**: LangChain + LangGraph
- **数据库**: PostgreSQL + SQLAlchemy (async)
- **认证**: JWT Token
- **任务队列**: Celery + Redis

### AI 层
- **云端大模型**: 通义千问 (DashScope API)
- **本地模型**: Ollama Qwen2-7B
- **RAG知识库**: AnythingLLM + ChromaDB

### 前端
- **框架**: Vue 3
- **可视化**: ECharts

## 项目结构

```
ecommerce-multi-agent/
├── backend/
│   └── app/
│       ├── agents/          # 6个专业化Agent
│       ├── tools/           # Agent工具集
│       ├── middleware/      # 中间件（认证、日志等）
│       ├── graph/           # LangGraph工作流定义
│       ├── models/          # SQLAlchemy数据模型
│       ├── utils/           # 工具函数
│       ├── config.py        # 配置管理
│       └── main.py          # FastAPI入口
├── frontend/                # Vue3 前端
├── database/                # 数据库迁移脚本
├── docs/                    # 项目文档
├── requirements.txt
├── .env.example
└── README.md
```

## 6大Agent设计

| Agent | 职责 |
|-------|------|
| **MarketAnalystAgent** | 市场趋势分析、竞品监测 |
| **CustomerInsightAgent** | 用户画像分析、行为预测 |
| **InventoryAgent** | 库存智能预测、补货建议 |
| **PricingAgent** | 动态定价策略、促销优化 |
| **CustomerServiceAgent** | 智能客服、情感分析 |
| **CoordinatorAgent** | 多Agent协同编排、决策汇总 |

## 快速开始

### 环境要求
- Python 3.11+
- PostgreSQL 15+
- Redis 7+
- Node.js 18+

### 安装

```bash
# 克隆项目
git clone <repo-url>
cd ecommerce-multi-agent

# 创建虚拟环境
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# 安装依赖
pip install -r requirements.txt

# 配置环境变量
cp .env .env
# 编辑 .env 填入真实配置

# 启动后端
cd backend
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### API文档
启动后访问:
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

## 开发规范

- 所有配置通过 `.env` 管理，不硬编码
- 使用 `async/await` 异步模式
- 遵循 PEP 8 代码风格
- 模块间低耦合，通过接口通信
- Agent 可独立开发、测试、部署

## License

MIT
