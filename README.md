# 篮球鞋电商客服 Agent

单商家、本地演示级的 AI 客服 Agent。消费者通过 `/chat` 进行文本多轮对话；后端完成知识检索、订单/物流/商品/售后查询、建单和转人工；客服通过 `/agent/*` 六个视图完成会话接管、工单、知识库、Mock 数据和 Agent 看板管理。

## 技术栈

- 后端：Python 3.11+、FastAPI、SQLAlchemy 2 async、LangChain `create_agent`
- 前端：React 19、Vite、TypeScript、Ant Design 6
- 模型：DeepSeek `deepseek-chat`
- Embedding：`qwen3.7-text-embedding-flash`（1024 维）
- 关系库：PostgreSQL 16
- 缓存：Redis 7
- 向量库：Milvus 2.5.9（dense + BM25 sparse + RRF）
- 鉴权：JWT（consumer / agent）
- 观测：Langfuse Cloud
- 评测：100 条固定评测集 + RAGAS 可选重算

## 文档

- 需求：[docs/需求文档-对齐定稿-V1.md](docs/需求文档-对齐定稿-V1.md)
- 技术方案：[docs/技术方案-V1.md](docs/技术方案-V1.md)
- 页面效果图：`系统试图/`

## 环境要求

- Docker Desktop（运行 PostgreSQL、Redis、Milvus；也支持全栈 Docker 启动）
- 本地开发：Python 3.11+、uv、Node.js 20+、npm

## 快速启动

### 1. 配置环境变量

先复制并编辑后端环境变量：

```powershell
Copy-Item backend\.env.example backend\.env
```

至少填写 `DEEPSEEK_API_KEY`、`EMBEDDING_API_KEY`、`EMBEDDING_BASE_URL`；需要观测时填写 `LANGFUSE_*`。
使用 Docker Compose 时，`DATABASE_URL`、`REDIS_URL`、`MILVUS_HOST` 会自动覆盖为 Compose 服务名，无需改成 `postgres/redis/milvus`。

### 2. 方式 A：Docker Compose 全栈启动（推荐）

```powershell
docker compose up -d --build
```

启动顺序：

1. `postgres`、`redis`、`milvus` 等待健康检查通过；
2. `backend-init` 执行 `alembic upgrade head`、`python -m app.seed`、`python -m app.seed_knowledge` 后退出；
3. `backend` 启动 FastAPI（8000）；
4. `frontend` 启动 Nginx（宿主机 5173，代理 `/api` 与 `/ws` 到 backend）。

访问地址：

- 消费者端：<http://127.0.0.1:5173/chat>
- 客服端：<http://127.0.0.1:5173/agent>
- 后端 Swagger：<http://127.0.0.1:8000/docs>

常用命令：

```powershell
docker compose ps
docker compose logs -f backend
docker compose up -d --build backend frontend
docker compose down
```

只启动基础设施（本地开发后端/前端时）：

```powershell
docker compose up -d postgres redis milvus
```

> 注意：`backend-init` 每次启动都会重置并重建 47 条知识 chunk（需要 Embedding API 可用）；已初始化环境下如只需重启服务，可执行 `docker compose up -d backend frontend`。

### 3. 方式 B：本地开发启动

#### 3.1 启动基础设施

```powershell
docker compose up -d postgres redis milvus
```

#### 3.2 初始化并启动后端

```powershell
cd backend
uv sync
uv run alembic upgrade head
uv run python -m app.seed
uv run python -m app.seed_knowledge
uv run uvicorn app.main:app --reload --port 8000
```

后端接口文档：<http://127.0.0.1:8000/docs>（当前未提供 `/health` 接口）。

#### 3.3 启动前端

```powershell
cd frontend
npm install
npm run dev
```

- 消费者端：<http://127.0.0.1:5173/chat>
- 客服端：<http://127.0.0.1:5173/agent>

Vite 开发服务器将 `/api`、`/ws` 代理到 `127.0.0.1:8000`。

## 预置账号

默认密码均为 `123456`。

| 角色 | 账号 |
|---|---|
| 消费者 | U001 `zhangsan`（张三）、U002 `lisi`（李四）、U003 `wangwu`（王五）、U004 `zhaoliu`（赵六） |
| 客服 | A001 `agent1`（客服小李）、A002 `agent2`（客服小张）、A003 `agent3`（客服小王） |

## 目录结构

```text
backend/
├── Dockerfile                  # uv + Uvicorn 后端镜像
├── .dockerignore
├── pyproject.toml / uv.lock
├── alembic/                    # 数据库迁移
├── app/
│   ├── api/                    # chat / agent / mock / dashboard
│   ├── agent/                  # prompt / tools / orchestrator
│   ├── rag/                    # embeddings / vector_store / service
│   ├── services/               # conversation / ticket / transfer / takeover / timeout / mock
│   ├── ws/                     # WebSocket manager + routes
│   ├── observability/          # Langfuse / intent / trace_context
│   ├── eval/                   # dataset/cases.json + run_eval.py
│   ├── seed.py                 # 关系表种子数据
│   └── seed_knowledge.py       # 47 条知识 chunk
└── tests/                      # 独立测试库 + Redis DB14 的 pytest

frontend/
├── Dockerfile                  # Node 构建 + Nginx 运行
├── nginx.conf                  # SPA fallback + /api、/ws 反向代理
├── .dockerignore
└── src/                        # 消费者页面 + 客服 6 视图

docs/                           # 需求文档与技术方案
系统试图/                       # 页面预览图
docker-compose.yml              # PostgreSQL + Redis + Milvus + backend-init/backend/frontend
```

## Docker 说明

- **后端镜像**：基于 `ghcr.io/astral-sh/uv:python3.12-bookworm-slim`；通过 `uv export --frozen --no-hashes --no-emit-project --no-dev` 导出锁定依赖，再用 `uv pip install --system` 安装，复制 `app/`、`alembic/`、`alembic.ini`，启动 `uvicorn app.main:app --host 0.0.0.0 --port 8000`。
- **前端镜像**：`node:20-alpine` 执行 `npm ci && npm run build`，运行阶段使用 `nginx:1.27-alpine` 托管 `dist`；Nginx 对 `/api` 关闭代理缓冲以支持 SSE 流式输出，对 `/ws/` 开启 WebSocket Upgrade 代理。
- **backend-init**：Compose 的一次性初始化任务，完成迁移、关系表 seed 和知识库 seed 后退出；`backend` 等待其成功后启动。
- **PyPI 镜像**：Dockerfile 支持 `UV_INDEX_URL` 构建参数（默认 `https://pypi.org/simple`）；国内网络可先执行 `$env:UV_INDEX_URL='https://pypi.tuna.tsinghua.edu.cn/simple'` 再执行 `docker compose build`。

## 测试与评测

### 单元/流程测试

```powershell
cd backend
uv run pytest -q
```

测试自动使用独立 PostgreSQL `ecommerce_test` 与 Redis DB 14，结束后清理；当前为 **21 passed, 5 skipped**（5 条为需要外部 DeepSeek/Embedding/Milvus 的条件测试，设置 `RUN_LLM_TESTS=1` 后运行）。

### Agent 评测

```powershell
cd backend
$env:EVAL_ENABLE_RAGAS='1'   # 可选；不设置时跳过 RAGAS
uv run python -m app.eval.run_eval --output-dir app/eval/results/full_run
```

只跑指定回归用例：

```powershell
uv run python -m app.eval.run_eval --case-id Q-024 --case-id K-014 --output-dir app/eval/results/regression
```

评测脚本使用独立 `ecommerce_eval` 库 + Redis DB 15，启动临时 uvicorn，通过真实 HTTP/SSE 调用 C2，并从 Langfuse 拉取工具/检索/Token/耗时。输出 `cases.json`、`report.json`、`report.md`。`backend/app/eval/results/` 已在 `.gitignore` 中忽略，不随代码提交。

当前已知评测状态：16 条历史失败回归 **15/16 通过**；O-006 专用发票仍为待处理用例。最新完整 100 条基线曾达到意图/工具/答案 **91% / 91% / 91%**，最终回归工具/动作正确率 **100%**。

## 当前进度与边界

- [x] P0 工程骨架、Docker Compose、环境变量、README
- [x] P1 数据层、迁移、seed、Milvus 知识集合
- [x] P2 JWT、C2 四状态、SSE、超时、Redis 锁（C2 重复请求幂等重放未实现）
- [x] P3 单 Agent 循环、8 工具、建单/转人工服务
- [x] P4 Milvus 混合检索、RAGService、知识 CRUD
- [x] P5 客服会话管理、待接管、工单、CAS 接管、WebSocket
- [x] P6 Mock CRUD、Langfuse、派生意图、日志 trace_id
- [x] P7 消费者聊天与客服 6 视图
- [x] P8 100 题评测集、回归脚本、独立测试库、Dockerfile 与文档同步

尚未实现/已知边界：

- 结构化订单/物流/售后卡片（V1 纯文本）；
- 本地指标看板与链路回放（当前看板提供 Langfuse UI 链接）；
- `HUMAN_ACTIVE` 下用户新消息的客服 WS 实时推送（当前通过 A2 拉取）；
- 统一外部服务重试/降级话术；Milvus/Embedding 异步化；
- 知识库 CRUD 路由当前未挂 agent JWT 鉴权依赖；
- O-006 专用发票政策口径与回归修复。
