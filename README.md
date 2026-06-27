# meeting-assistant-backend

会议记录助手项目的 Python 后端（FastAPI）。

> 📐 完整架构设计请见 [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)

---

## 快速开始

### 1. 准备环境变量

```bash
cp .env.example .env
# 按需修改 PORT / CORS_ORIGINS 等
```

### 2. 启动服务

```bash
./run.sh                            # 一键脚本（自动建虚拟环境 + 装依赖 + 启动）
```

或手动：

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

启动成功后：

- 接口根：<http://127.0.0.1:8000/api/v1>
- Swagger 文档：<http://127.0.0.1:8000/docs>
- ReDoc：<http://127.0.0.1:8000/redoc>
- 健康检查：<http://127.0.0.1:8000/api/v1/health>

### 3. 试一下第一个接口

```bash
curl http://127.0.0.1:8000/api/v1/tasks/mine
```

会返回 mock 数据中 `visibility == public` 的任务列表。

---

## 项目结构

```
.
├── app/
│   ├── main.py              # FastAPI 入口
│   ├── core/                # 配置 / CORS / 日志 / 鉴权
│   ├── api/v1/              # 路由
│   ├── schemas/             # Pydantic 请求/响应模型
│   ├── services/            # 业务编排
│   └── data/
│       ├── static/          # 默认值（PM 可编辑、随代码版本控制）
│       └── mock/            # 临时假数据（迁数据库后删除）
├── docs/
│   └── ARCHITECTURE.md      # 架构设计文档
├── tests/
├── requirements.txt
├── run.sh
└── .env.example
```

## 当前实现里程碑

✅ **M1：接口骨架 + Mock 数据**

- [x] 项目骨架
- [x] CORS 配置
- [x] `GET /api/v1/tasks/mine` 读 mock JSON

下一步：M2 任务全链路（上传 → ASR → LLM → SSE 推送），详见架构文档 §15。

---

## 静态数据 vs 动态数据

| 类型 | 位置 | 谁维护 | 何时变 |
|---|---|---|---|
| **静态默认数据** | `app/data/static/*.json` | PM 直接编辑后提交 | 季度级 |
| **动态业务数据** | `app/data/mock/*.json`（临时）<br>→ PostgreSQL（M5 后） | 系统自动写入 | 实时 |

切换方式：`.env` 里 `USE_MOCK_DATA=false` 启用数据库。
