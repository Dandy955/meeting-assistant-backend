"""任务服务层。

当前阶段：从 mock JSON 读取。
未来：换成基于 SQLAlchemy 的 repository，路由层 / schema 不变。
"""
import json
from pathlib import Path

from app.core.config import get_settings
from app.schemas.task import TaskSummary


class TaskService:
    def __init__(self) -> None:
        self.settings = get_settings()

    # ------- 数据加载 -------
    def _load_mock_tasks(self) -> list[dict]:
        path: Path = self.settings.mock_data_dir / "tasks.json"
        if not path.exists():
            return []
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)

    # ------- 业务方法 -------
    def list_my_tasks(self, owner_token: str | None = None) -> list[TaskSummary]:
        """返回当前用户可见的任务。

        Mock 阶段：忽略 owner_token，过滤掉 visibility != public 的任务，
        模拟「被用户清理 / 超期隐藏后用户端不可见」的语义。
        """
        raw = self._load_mock_tasks()
        items = [
            TaskSummary.model_validate(t)
            for t in raw
            if t.get("visibility") == "public"
        ]
        # 按上传时间倒序
        items.sort(key=lambda t: t.uploadedAt, reverse=True)
        return items

    def list_all_tasks_for_admin(self) -> list[TaskSummary]:
        """管理员看全量。"""
        raw = self._load_mock_tasks()
        items = [TaskSummary.model_validate(t) for t in raw]
        items.sort(key=lambda t: t.uploadedAt, reverse=True)
        return items


# 简单的服务实例工厂；后续可接 FastAPI Depends
def get_task_service() -> TaskService:
    return TaskService()
