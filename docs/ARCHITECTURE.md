# 会议记录助手 · 后端架构设计文档

> 文档版本：v1.0  
> 适用项目：meeting-assistant-backend  
> 技术栈：Python 3.11 + FastAPI + Uvicorn + Pydantic v2  
> 目标读者：后端 / 全栈工程师、PM、运维

---

## 目录

1. [项目概述与业务背景](#1-项目概述与业务背景)
2. [技术选型与理由](#2-技术选型与理由)
3. [总体架构](#3-总体架构)
4. [项目目录结构](#4-项目目录结构)
5. [数据分层策略](#5-数据分层策略)
6. [API 模块设计](#6-api-模块设计)
7. [完整接口清单](#7-完整接口清单)
8. [数据模型 (Pydantic + 未来 DB Schema)](#8-数据模型)
9. [SSE 实时事件](#9-sse-实时事件)
10. [大文件分片上传](#10-大文件分片上传)
11. [鉴权与权限模型](#11-鉴权与权限模型)
12. [外部依赖：ASR / LLM 接入](#12-外部依赖asr--llm-接入)
13. [部署与开发流程](#13-部署与开发流程)
14. [测试策略](#14-测试策略)
15. [演进路线 (Mock → DB)](#15-演进路线)

---

## 1. 项目概述与业务背景

**业务定位**：「会议记录助手」是一个企业内部使用的会议音视频转写平台。用户上传一份会议音/视频，平台并行调度多家 ASR（语音识别）引擎转写，再由 LLM 对多路 ASR 结果做融合、纠错、按说话人分段，最终输出一份可在线编辑、可导出 Markdown/TXT 的会议逐字稿。

**两类用户**：

- **用户端（user-side）**：上传文件、维护热词、查看进度、编辑逐字稿、导出
- **管理端（admin-side）**：任务总览与详情、热词全局管理、ASR/LLM 配置、提示词版本管理、账户安全

**后端职责**：

1. 接收音视频文件（支持大文件分片上传）
2. 调度多路 ASR 并发转写、做 LLM 融合与评分
3. 维护任务生命周期（创建 → 上传 → 排队 → ASR → LLM 融合 → 完成 / 失败）
4. 通过 SSE 推送实时状态给前端
5. 提供逐字稿编辑、说话人重命名、导出能力
6. 管理端配置中心：ASR 引擎、LLM 模型、提示词版本
7. 鉴权（管理员账户、修改密码、密保问题重置）

**非业务目标**：不做 IM、不做实时音视频、不做权限多租户。

## 2. 技术选型与理由

| 层 | 选型 | 理由 |
|---|---|---|
| 语言 | Python 3.11+ | 团队偏好；ASR/LLM SDK 多为 Python 优先 |
| Web 框架 | **FastAPI** | 异步原生、Pydantic 类型校验、自动生成 OpenAPI/Swagger 文档、SSE 友好 |
| ASGI 服务器 | Uvicorn (生产 + Gunicorn worker) | 与 FastAPI 官方推荐组合 |
| 数据校验 | Pydantic v2 | 与 FastAPI 深度集成、性能好 |
| 持久化（未来） | PostgreSQL 16 + SQLAlchemy 2.x (async) | 任务状态、用户、配置、版本历史均需关系建模 |
| 缓存 / 队列（未来） | Redis 7 + RQ 或 Celery | ASR 调度异步、限流、排队 |
| 对象存储 | 本地 `uploads/`（开发） / S3 兼容（生产） | 大文件成本与持久性 |
| 实时推送 | **SSE**（Server-Sent Events） | 单向推送，比 WebSocket 简单；nginx 友好 |
| 文档 | Swagger UI（`/docs`）+ ReDoc（`/redoc`）+ 本设计文档 | 接口契约自动同步 |
| 测试 | pytest + httpx.AsyncClient | 异步友好 |
| 静态分析 | ruff + mypy（非阻断） | 轻量、快 |
| 依赖管理 | pip + requirements.txt | 简单可控；后期可迁 uv / poetry |

**为什么不选 Django + DRF**：本项目 80% 是 IO 密集（ASR 转写、LLM 调用、大文件上传），Django 的同步 ORM + 多进程模型不如 FastAPI + asyncio 自然；且 Django Admin 在本项目不需要（前端有完整的管理后台）。

**为什么不选 Flask**：Flask 没有原生异步、没有内置数据校验、没有自动 OpenAPI，需要手动拼接 marshmallow + flasgger + flask-asyncio，效益不如直接选 FastAPI。

## 3. 总体架构

```
┌──────────────────────────────────────────────────────────────────────┐
│                          浏览器 (用户端 / 管理端)                       │
│   - 用户端 SPA (React + TS) / 原型 HTML                                │
│   - 管理后台 SPA                                                       │
└─────────────────────────────┬────────────────────────────────────────┘
                              │  HTTPS · JSON · SSE · multipart
┌─────────────────────────────▼────────────────────────────────────────┐
│                    Nginx / 反向代理（生产环境）                          │
│   - TLS 终结  - SSE 关闭 buffer  - 大文件透传                          │
└─────────────────────────────┬────────────────────────────────────────┘
                              │
┌─────────────────────────────▼────────────────────────────────────────┐
│                       FastAPI 应用 (Uvicorn worker)                    │
│  ┌──────────────────────────────────────────────────────────────┐    │
│  │  路由层 (app/api/v1)                                           │    │
│  │  tasks · admin · upload · auth · config · events(SSE)        │    │
│  └──────────────────┬───────────────────────────────────────────┘    │
│  ┌──────────────────▼───────────────────────────────────────────┐    │
│  │  服务层 (app/services)  业务编排：上传 → ASR → LLM → 落盘 / 推送 │    │
│  └──────┬────────────┬─────────────────────┬────────────────────┘    │
│         │            │                     │                          │
│  ┌──────▼──────┐ ┌───▼───────────────┐ ┌──▼─────────────────────┐    │
│  │ 数据访问层    │ │ 外部适配器          │ │ 事件总线（内存版）         │    │
│  │ (现：JSON     │ │ ASR / LLM / OSS    │ │ → SSE 推送给前端          │    │
│  │  Mock)       │ │                    │ │                         │    │
│  │ (后：SQLA)    │ │                    │ │                         │    │
│  └──────┬──────┘ └────────────────────┘ └─────────────────────────┘   │
└─────────┼──────────────────────────────────────────────────────────────┘
          │
   ┌──────▼──────────────┐  ┌──────────────────┐  ┌─────────────────┐
   │ 静态数据 (PM 维护)    │  │ Mock 数据 (临时)   │  │ 数据库 (未来)    │
   │ app/data/static/    │  │ app/data/mock/   │  │ PostgreSQL      │
   │ - 默认热词           │  │ - 任务列表        │  │ - tasks         │
   │ - 默认提示词         │  │ - 任务详情        │  │ - asr_runs      │
   │ - 默认 ASR/LLM 模板  │  │ - 配置中心        │  │ - llm_runs      │
   └─────────────────────┘  └──────────────────┘  └─────────────────┘
```

**分层职责**：

- **路由层**（`app/api/v1/*.py`）：仅做参数解析、调用服务层、序列化返回。不写业务逻辑。
- **服务层**（`app/services/*.py`）：编排业务流程，调用数据层 + 外部适配器。
- **数据层**（`app/data/`）：当前是 JSON 文件读写，未来替换为 SQLAlchemy Repository。
- **Schemas**（`app/schemas/*.py`）：Pydantic 模型，定义请求/响应契约，也是 OpenAPI 数据源。
- **核心**（`app/core/`）：配置加载、CORS、日志、鉴权依赖。

## 4. 项目目录结构

```
meeting-assistant-backend/
├── README.md                    # 项目说明
├── requirements.txt             # 依赖
├── .env.example                 # 环境变量模板
├── .gitignore
├── run.sh                       # 一键启动
├── docs/
│   └── ARCHITECTURE.md          # 本文档
├── app/
│   ├── __init__.py
│   ├── main.py                  # FastAPI 入口
│   ├── core/
│   │   ├── config.py            # Settings (pydantic-settings)
│   │   ├── cors.py
│   │   ├── logging.py
│   │   └── security.py          # 鉴权依赖
│   ├── api/
│   │   └── v1/
│   │       ├── tasks.py         # 用户端任务
│   │       ├── admin.py         # 管理员任务 / 配置
│   │       ├── upload.py        # 文件上传（分片）
│   │       ├── auth.py          # 登录 / 改密 / 重置
│   │       ├── config.py        # 默认热词 / 提示词
│   │       └── events.py        # SSE 推送
│   ├── schemas/                 # Pydantic 模型
│   │   ├── task.py
│   │   ├── upload.py
│   │   ├── auth.py
│   │   └── admin_config.py
│   ├── services/                # 业务编排
│   │   ├── task_service.py
│   │   ├── upload_service.py
│   │   ├── auth_service.py
│   │   ├── asr_service.py
│   │   └── llm_service.py
│   ├── data/
│   │   ├── static/              # PM 可编辑：默认配置（提交进 git）
│   │   │   ├── hotwords_default.json
│   │   │   └── prompts_default.json
│   │   └── mock/                # 临时假数据（迁 DB 后删除）
│   │       ├── tasks.json
│   │       ├── task_detail.json
│   │       ├── asr_config.json
│   │       ├── llm_config.json
│   │       └── prompt_versions.json
│   └── static_demo/             # （可选）挂载原型 HTML 供本地预览
└── tests/
    ├── conftest.py
    └── test_tasks.py
```

**关键约定**：

- `app/data/static/` —— **PM 可直接编辑**的默认值，跟随代码版本管理（如默认热词、默认提示词）。
- `app/data/mock/` —— **临时假数据**，仅用于前端联调，所有 mock 字段未来都会被数据库取代。Code 里通过 `settings.use_mock_data` 开关切换。
- 所有路由都挂在 `/api/v1/...` 下，便于未来 `/api/v2` 平滑迁移。

## 5. 数据分层策略

项目把数据分成 **三类**，每类有不同的存放方式、维护人、变更频率：

| 类别 | 位置 | 维护人 | 变更频率 | 例子 | 持久层 |
|---|---|---|---|---|---|
| **静态默认数据** | `app/data/static/` | PM / 产品 | 季度级 | 默认热词列表、默认提示词 | JSON 文件 (随代码) |
| **动态业务数据** | `app/data/mock/` (临时)<br>→ PostgreSQL (未来) | 系统自动写入 | 实时 | 任务、ASR 结果、LLM 结果、版本历史 | 当前：JSON Mock<br>未来：DB |
| **运行时配置** | `.env` / `app/data/static/asr_llm_config.json` | 运维 | 月级 | ASR Key 的环境变量名、LLM endpoint | 环境变量 + 配置文件 |

**为什么这样分**：

- 静态默认数据需要被 PM 频繁微调、且要进版本控制审计 → 放仓库
- 动态业务数据量大、读写并发高、需要事务 → 数据库
- 密钥类信息不能进仓库 → 环境变量

**Mock → DB 切换契约**：

1. 所有 mock JSON 文件的字段名 = 未来表字段名（蛇形命名）
2. 服务层调用统一通过 `repo.get_tasks()` / `repo.create_task()` 等接口
3. 切换时只改 `app/data/repositories.py` 实现，路由 + 服务层不动
4. `.env` 中 `USE_MOCK_DATA=false` 时启用 DB 路径

## 6. API 模块设计

按业务领域切分，每个模块一个 router 文件：

| 模块 | 路径前缀 | 主要职责 |
|---|---|---|
| 用户任务 | `/api/v1/tasks` | 我的任务列表、创建任务、上报失败、隐藏 |
| 管理员任务 | `/api/v1/admin/tasks` | 全量任务、详情、批量删除 |
| 文件上传 | `/api/v1/upload` | 分片上传 init / chunk / process |
| 鉴权 | `/api/v1/auth` | 登录、改密、密保问题、忘记密码 |
| 配置中心 | `/api/v1/admin/config` | ASR / LLM 配置、连通性测试 |
| 提示词 | `/api/v1/admin/prompts` | 版本管理、保存、采纳、导出 |
| 热词 | `/api/v1/hotwords` | 默认热词、上传/下载 |
| 静态/默认 | `/api/v1/defaults` | 默认热词、默认提示词（前端首次加载） |
| 事件流 | `/api/v1/events` | SSE 推送（task:created / update / completed / failed） |

**版本化策略**：所有路由挂 `/api/v1/`。未来不兼容改动直接出 `/api/v2/`，老接口保留 N 个月。

## 7. 完整接口清单

> 凡标注「✅ v1」的为本里程碑已实现；其他为已规划，按里程碑陆续上线。

### 7.1 用户端任务

| 方法 | 路径 | 说明 | 状态 |
|---|---|---|---|
| GET | `/api/v1/tasks/mine` | 我的任务历史（30 天内） | ✅ v1 |
| POST | `/api/v1/tasks` | 创建任务 | 规划 |
| GET | `/api/v1/tasks/{id}` | 单任务详情（用户视角） | 规划 |
| POST | `/api/v1/tasks/{id}/failed` | 上报失败 | 规划 |
| DELETE | `/api/v1/tasks/{id}/from-mine` | 从我的列表清理（管理员仍可见） | 规划 |
| PATCH | `/api/v1/tasks/{id}/transcript` | 保存逐字稿编辑 | 规划 |
| POST | `/api/v1/tasks/{id}/rename-speaker` | 全局重命名说话人 | 规划 |
| GET | `/api/v1/tasks/{id}/export` | 导出 md/txt | 规划 |

### 7.2 文件上传

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/v1/upload/init` | 申请上传 ID（含分片大小、断点续传） |
| POST | `/api/v1/upload/chunk` | 上传单个分片 |
| POST | `/api/v1/upload/process` | 全部分片上传完成后通知处理 |

### 7.3 鉴权

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/v1/auth/login` | 管理员登录 |
| POST | `/api/v1/auth/change-password` | 修改密码 |
| POST | `/api/v1/auth/reset-password` | 通过密保问题重置密码 |
| GET | `/api/v1/auth/security-question` | 获取密保问题 |

### 7.4 管理端

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/v1/admin/tasks` | 全量任务（含已超期 / 已被用户清理） |
| GET | `/api/v1/admin/tasks/{id}` | 任务详情（含 ASR 引擎运行、LLM 评分等） |
| DELETE | `/api/v1/admin/tasks/{id}` | 永久删除 |
| POST | `/api/v1/admin/tasks/batch-delete` | 批量删除 |

### 7.5 配置中心

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/v1/admin/config/asr` | ASR 引擎列表 |
| PUT | `/api/v1/admin/config/asr` | 保存 ASR 配置 |
| POST | `/api/v1/admin/config/asr/{id}/test` | 测试 ASR 连通性 |
| GET | `/api/v1/admin/config/llm` | LLM 配置 |
| PUT | `/api/v1/admin/config/llm` | 保存 LLM 配置 |
| POST | `/api/v1/admin/config/llm/test` | 测试 LLM 连通性 |
| GET | `/api/v1/admin/config/logo` | 上传/读取 LOGO |

### 7.6 提示词版本

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/v1/admin/prompts/{kind}/versions` | kind ∈ {fusion, scoring}；返回所有版本 |
| POST | `/api/v1/admin/prompts/{kind}/versions` | 保存新版本（命名规则 YYYYMMDD + 用户名 + V1/V2）|
| POST | `/api/v1/admin/prompts/{kind}/versions/{vid}/activate` | 启用版本 |
| GET | `/api/v1/admin/prompts/{kind}/export` | 导出全部版本 |

### 7.7 默认值（用户端首次加载）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/v1/defaults/hotwords` | 默认热词 |
| GET | `/api/v1/defaults/prompts` | 默认提示词 |

### 7.8 SSE 事件流

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/v1/events` | 订阅 task:created / update / completed / failed |

## 8. 数据模型

### 8.1 Pydantic 响应模型（节选 · 完整见 `app/schemas/`）

```python
class TaskSummary(BaseModel):
    id: str
    file_name: str
    file_size_bytes: int
    duration_seconds: float | None
    status: Literal["uploading", "queued", "asr", "llm", "completed", "failed"]
    stage_label: str
    user_total_seconds: float | None
    created_at: datetime
    visibility: Literal["user_visible", "user_deleted", "expired"]

class TaskDetail(TaskSummary):
    user_stages: list[StageRow]          # 3 行：上传 / ASR / 整理
    backend_actions: list[ActionRow]      # 后台真实动作耗时
    engine_runs: list[EngineRun]          # 每个 ASR 引擎
    llm_fusion_result: str | None
    llm_scoring: list[EngineScore]
    user_edited_result: str | None
    hot_words: list[HotWord]              # 含来源（declaredByUser / system）

class EngineRun(BaseModel):
    engine_id: str
    engine_name: str
    started_at: datetime
    ended_at: datetime | None
    status: Literal["running", "succeeded", "failed"]
    chars_count: int | None
    raw_text: str | None
```

### 8.2 未来 DB Schema（PostgreSQL）

```sql
CREATE TABLE tasks (
  id              TEXT PRIMARY KEY,           -- 'tsk_xxx'
  user_id         TEXT NOT NULL,
  file_name       TEXT NOT NULL,
  file_size_bytes BIGINT NOT NULL,
  duration_sec    NUMERIC,
  status          TEXT NOT NULL,
  stage_label     TEXT,
  visibility      TEXT NOT NULL DEFAULT 'user_visible',
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  completed_at    TIMESTAMPTZ,
  error_message   TEXT
);

CREATE TABLE engine_runs (
  id            BIGSERIAL PRIMARY KEY,
  task_id       TEXT REFERENCES tasks(id) ON DELETE CASCADE,
  engine_id     TEXT NOT NULL,
  started_at    TIMESTAMPTZ,
  ended_at      TIMESTAMPTZ,
  status        TEXT NOT NULL,
  chars_count   INT,
  raw_text      TEXT,
  llm_score     NUMERIC(3,1)
);

CREATE TABLE llm_runs (
  id            BIGSERIAL PRIMARY KEY,
  task_id       TEXT REFERENCES tasks(id) ON DELETE CASCADE,
  prompt_version_id TEXT,
  fusion_text   TEXT,
  started_at    TIMESTAMPTZ,
  ended_at      TIMESTAMPTZ
);

CREATE TABLE prompt_versions (
  id            TEXT PRIMARY KEY,           -- 'pv_xxx'
  kind          TEXT NOT NULL,              -- 'fusion' | 'scoring'
  label         TEXT NOT NULL,              -- 'YYYYMMDD admin' / 'YYYYMMDD admin V2'
  content       TEXT NOT NULL,
  is_default    BOOLEAN DEFAULT false,
  is_active     BOOLEAN DEFAULT false,
  created_by    TEXT NOT NULL,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE hotwords (
  id            BIGSERIAL PRIMARY KEY,
  word          TEXT NOT NULL UNIQUE,
  is_default    BOOLEAN DEFAULT false,
  declared_by_user BOOLEAN DEFAULT false,
  created_at    TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE admin_accounts (
  username      TEXT PRIMARY KEY,
  password_hash TEXT NOT NULL,
  security_question TEXT,
  security_answer_hash TEXT,
  updated_at    TIMESTAMPTZ DEFAULT now()
);
```

## 9. SSE 实时事件

**为什么用 SSE 而不是 WebSocket**：

- 任务进度只需服务器 → 客户端单向推送
- SSE 是普通 HTTP，nginx / 负载均衡器无需特殊配置
- 浏览器原生 `EventSource`，自动重连
- 一个连接订阅所有任务，前端按 task_id 路由

**事件清单**：

| 事件名 | 时机 | 载荷 |
|---|---|---|
| `task:created` | 创建任务后 | `{id, file_name, status}` |
| `task:update` | 阶段切换 / 进度变化 | `{id, status, stage_label, percent}` |
| `task:completed` | 处理完成 | `{id, transcript_url}` |
| `task:failed` | 处理失败 | `{id, error_message}` |

**实现**：使用 `sse-starlette`，结合内存版事件总线（`asyncio.Queue`），生产环境替换为 Redis Pub/Sub 即可。

**Nginx 必须配置**：

```nginx
location /api/v1/events {
    proxy_pass http://backend;
    proxy_http_version 1.1;
    proxy_set_header Connection '';
    proxy_buffering off;             # 关键
    proxy_cache off;
    proxy_read_timeout 24h;
}
```

## 10. 大文件分片上传

**触发**：文件 > 15MB 走分片上传，否则单请求直传。

**协议**：

```
1. 客户端  → POST /api/v1/upload/init
            { file_name, total_size, mime, sha256 }
   服务端  ← { upload_id, chunk_size: 5MB, received_chunks: [0,1,…] }

2. 客户端  → POST /api/v1/upload/chunk
            multipart: upload_id, index, chunk
   服务端  ← { received_chunks: [...] }

3. 客户端  → POST /api/v1/upload/process
            { upload_id, hotwords: [...], mode: auto|fast|quality }
   服务端  ← { task_id }   并开始异步处理；通过 SSE 推进度
```

**关键点**：

- 服务端按 `upload_id` 落盘到 `uploads/{upload_id}/{index}.bin`
- `init` 接口返回 `received_chunks`，支持断点续传
- `process` 时校验 sha256，合并分片为最终文件，写入对象存储
- 失败分片可重试到 5 次（前端控制）
- 单分片超时 5 分钟，整体上传无上限

## 11. 鉴权与权限模型

**用户角色**：

- 用户端无登录（局域网内部使用，按 IP / Cookie 跟踪 owner_token）
- 管理端单一 `admin` 账户，初始密码由 `.env` 配置

**鉴权方式**：

- 管理员登录后服务端签发 **HttpOnly Cookie + JWT** (`session`)
- 中间件 `require_admin` 校验 cookie 后挂到 `request.state.admin`
- 用户端 owner_token 通过 cookie 自动维持，无需登录

**密码处理**：

- bcrypt 哈希（`passlib[bcrypt]`），never plain
- 密保问题：问题文本明文存，答案 bcrypt 哈希存
- 改密 / 重置后强制重新登录

**速率限制**：

- 登录接口：5 次/分钟，超出锁定 5 分钟（基于 IP）
- 上传接口：单用户并发不超过 2 个任务

## 12. 外部依赖：ASR / LLM 接入

**适配器模式**：所有 ASR / LLM 实现统一接口，配置中心可热切换。

```python
# app/services/asr_service.py
class ASREngine(Protocol):
    id: str
    name: str
    async def transcribe(self, audio_path: Path, hotwords: list[str]) -> ASRResult: ...

# 实现：AzureWhisperEngine, XfyunRAASRengine, AliyunNLSEngine, …
```

**凭证存放原则**：

- 所有 API Key / Secret 仅以 **环境变量名**保存在配置文件中（如 `XFYUN_APP_ID`）
- 实际值从 `.env` 读取，从不进 git
- 前端 UI 展示的是**变量名明文**（带复制按钮），不打码、不展示真实值

**LLM 提示词**：

- 三类：fusion（融合）/ scoring（评分）/ classify（说话人分类）
- 每类支持多版本，激活其一
- V0 永远是「20260606 默认提示词」，不可删除
- 用户保存版本命名：`YYYYMMDD username`，同名追加 `V1` `V2`

## 13. 部署与开发流程

### 13.1 本地开发

```bash
git clone <repo>
cd meeting-assistant-backend
cp .env.example .env
./run.sh                       # 自动建 venv、装依赖、启服务（端口 8000）
# 访问 http://127.0.0.1:8000/docs 查看 Swagger
```

或手动：

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### 13.2 生产部署（参考）

```bash
gunicorn app.main:app \
  -k uvicorn.workers.UvicornWorker \
  -w 4 -b 0.0.0.0:8000 \
  --timeout 120 \
  --access-logfile - --error-logfile -
```

systemd 单元 + nginx 反代 + Let's Encrypt 证书。

### 13.3 Docker（规划）

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
CMD ["gunicorn", "app.main:app", "-k", "uvicorn.workers.UvicornWorker", "-w", "4", "-b", "0.0.0.0:8000"]
```

### 13.4 环境变量

见 `.env.example`：`PORT`、`CORS_ORIGINS`、`USE_MOCK_DATA`、`DATABASE_URL`（未来）、各 ASR / LLM 凭证。

## 14. 测试策略

| 层 | 工具 | 覆盖目标 |
|---|---|---|
| 单元 | pytest | 服务层纯逻辑（提示词合成、时长估算、版本命名规则）|
| 接口 | pytest + httpx.AsyncClient | 所有路由的请求/响应契约 |
| 集成 | pytest + docker-compose | DB + Redis + 真实 ASR (mock server) |
| 契约 | schemathesis 跑 OpenAPI | 防止前后端契约漂移 |

CI 上 `pytest --cov=app --cov-fail-under=70`。

## 15. 演进路线

| 里程碑 | 范围 | 状态 |
|---|---|---|
| **M1** 接口骨架 + Mock | 项目骨架、CORS、`GET /api/v1/tasks/mine` 读 mock JSON | ✅ 本次 |
| M2 任务全链路 | 上传 → ASR → LLM → 完成；SSE 推送；管理端列表 | 规划 |
| M3 鉴权 + 账户安全 | 登录、改密、密保问题、HttpOnly Cookie + JWT | 规划 |
| M4 配置中心 | ASR/LLM 增删改、连通性测试、提示词版本管理 | 规划 |
| M5 PostgreSQL | 把 `app/data/mock/*.json` 替换为 SQLAlchemy；`USE_MOCK_DATA=false` 切换 | 规划 |
| M6 Redis + 队列 | 任务调度、限流、分布式 SSE | 规划 |
| M7 对象存储 + Docker | S3 / OSS、容器化、CI/CD | 规划 |

**Mock → DB 切换清单**：

- [ ] `tasks.json` → `tasks` 表 + Repository
- [ ] `task_detail.json` → `engine_runs` / `llm_runs` 表
- [ ] `asr_config.json` → `asr_engines` 表
- [ ] `llm_config.json` → `llm_config` 表
- [ ] `prompt_versions.json` → `prompt_versions` 表

每个迁移都遵循「先双写、再切读、最后下线 mock」三步走，确保零停机。

---

**文档结束**。如有疑问，请联系后端负责人。
