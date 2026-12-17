# 篮球鞋电商客服 Agent

单商家、本地演示级的 AI 客服 Agent。通过文本多轮对话处理售前、售中、售后问题，支持知识库问答、订单/物流/售后查询、建单和转人工，并提供客服工作台。

## 技术栈

- 后端：Python + FastAPI + LangChain
- 前端：React + Vite + TypeScript + Ant Design
- 模型：DeepSeek-chat
- Embedding：qwen3.7-text-embedding-flash（1024 维）
- 数据库：PostgreSQL 16
- 向量库：Milvus Standalone
- 缓存：Redis 7
- 观测：Langfuse Cloud

## 文档

- 需求：`docs/需求文档-对齐定稿-V1.md`
- 技术方案：`docs/技术方案-V1.md`
- 页面预览：`系统试图/`

## 环境要求

- Docker Desktop（运行 PostgreSQL、Redis、Milvus）
- Python 3.11+
- uv
- Node.js 20+（推荐 24）与 npm

## 快速启动

### 1. 启动基础设施

```powershell
docker compose up -d
docker compose ps
```

### 2. 配置环境变量

```powershell
Copy-Item backend\.env.example backend\.env
```

编辑 `backend\.env`，填入 DeepSeek、Embedding、Langfuse 等密钥。

### 3. 启动后端

```powershell
cd backend
uv sync
uv run uvicorn app.main:app --reload --port 8000
```

健康检查：<http://127.0.0.1:8000/health>

### 4. 启动前端

```powershell
cd frontend
npm install
npm run dev
```

- 消费者端：<http://127.0.0.1:5173/chat>
- 客服端：<http://127.0.0.1:5173/agent>

## 目录结构

```text
backend/    FastAPI 后端
frontend/   React 前端
docs/       需求与技术方案文档
系统试图/   页面效果图
eval/       评测集（待实现）
```

## 当前进度

- [x] P0 骨架：Git、后端、前端、Docker Compose、环境变量、README
- [ ] P1 数据层与种子数据
- [ ] P2 鉴权与 C2 状态主链
- [ ] P3 Agent 执行层
- [ ] P4 RAG
- [ ] P5 客服服务与 WebSocket
- [ ] P6 Mock + 可观测 + 看板
- [ ] P7 前端全量联调
- [ ] P8 评测与交付