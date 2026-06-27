"""任务相关的 Pydantic 模型。

字段命名与 mock JSON 一致（驼峰式），与未来 DB schema 字段（蛇形）之间在
service 层做映射，路由层 / 前端不感知差异。
"""
from typing import Literal, Optional

from pydantic import BaseModel, Field


HotWord = dict  # 简化：{"word": str, "hits": int}


class TaskSummary(BaseModel):
    """用户端历史记录 / 管理员任务总览的列表项。"""

    id: str = Field(..., description="任务 ID")
    file: str = Field(..., description="文件名")
    sizeMB: float = Field(..., description="文件大小（MB）")
    durationMin: float = Field(..., description="音频时长（分钟）")
    uploader: str = Field(..., description="上传者标识（局域网 owner_token 前缀）")
    uploadedAt: str = Field(..., description="上传时间 YYYY-MM-DD HH:mm")
    status: Literal["completed", "processing", "failed"]
    visibility: Literal["public", "cleared", "hidden"]
    estimatedMs: int = Field(..., description="预估耗时（毫秒）")
    actualMs: Optional[int] = Field(None, description="实际耗时（毫秒），未完成为 null")
    currentStage: Optional[Literal["upload", "asr", "llm"]] = None
    failReason: Optional[str] = None
    hotWords: list[HotWord] = Field(default_factory=list)


class TaskListResponse(BaseModel):
    """`GET /api/v1/tasks/mine` 的响应。"""

    items: list[TaskSummary]
    total: int
