"""FastAPI 入口。

启动：
    uvicorn app.main:app --reload --port 8000
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.api.v1 import tasks as tasks_router
from app.core.config import get_settings


settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 启动时
    print(f"[backend] use_mock_data = {settings.use_mock_data}")
    print(f"[backend] cors_origins  = {settings.cors_origin_list}")
    yield
    # 关闭时（占位）


app = FastAPI(
    title="会议记录助手 · 后端 API",
    description=(
        "Meeting Assistant Backend.\n\n"
        "完整架构请见 `docs/ARCHITECTURE.md`。"
    ),
    version=__version__,
    lifespan=lifespan,
)


# ───── CORS ─────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ───── 路由挂载 ─────
app.include_router(tasks_router.router, prefix="/api/v1")


# ───── 健康检查 ─────
@app.get("/api/v1/health", tags=["meta"])
def health():
    return {"status": "ok", "version": __version__, "useMockData": settings.use_mock_data}


# ───── 根路径友好提示 ─────
@app.get("/api/v1", tags=["meta"])
def root_info():
    return JSONResponse({
        "name": "meeting-assistant-backend",
        "version": __version__,
        "docs": "/docs",
        "redoc": "/redoc",
        "health": "/api/v1/health",
    })


# ───── 可选：本地预览时挂载原型 HTML ─────
# 当设置了 STATIC_DEMO_DIR 环境变量时，把原型 HTML 挂在 /demo 路径下，
# 方便不打开两个端口就能演示「前端 → 后端 API」联通。
if settings.static_demo_dir and settings.static_demo_dir.exists():
    app.mount(
        "/demo",
        StaticFiles(directory=str(settings.static_demo_dir), html=True),
        name="demo",
    )
    print(f"[backend] mounted demo at /demo from {settings.static_demo_dir}")

    @app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
    def _root_to_demo():
        return RedirectResponse(url="/demo/")
