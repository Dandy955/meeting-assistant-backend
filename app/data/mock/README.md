# Mock 数据目录

⚠️ **本目录为临时假数据**，仅用于前后端联调阶段。

接入数据库后（里程碑 M5），这里的 JSON 文件将被 `app/data/repositories/*.py` 中
基于 SQLAlchemy 的真实查询替代，整个目录会被删除。

切换方式：在 `.env` 中设置 `USE_MOCK_DATA=false`，路由层会自动走 DB 实现。

## 文件清单

| 文件 | 对应表 | 对应接口 |
|---|---|---|
| `tasks.json` | `tasks` | `GET /api/v1/tasks/mine`, `GET /api/v1/admin/tasks` |
| `task_detail.json` | `tasks` + `engine_runs` + `llm_runs` | `GET /api/v1/admin/tasks/{id}` |
| `asr_config.json` | `asr_engines` | `GET /api/v1/admin/config/asr` |
| `llm_config.json` | `llm_config` | `GET /api/v1/admin/config/llm` |
| `prompt_versions.json` | `prompt_versions` | `GET /api/v1/admin/prompts/{kind}/versions` |
