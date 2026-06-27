"""用户端任务路由。"""
from fastapi import APIRouter, Depends

from app.schemas.task import TaskListResponse
from app.services.task_service import TaskService, get_task_service


router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get(
    "/mine",
    response_model=TaskListResponse,
    summary="我的任务历史",
    description=(
        "返回当前用户可见的任务历史列表。\n\n"
        "Mock 阶段：忽略身份，仅返回 visibility == public 的任务，按上传时间倒序。"
    ),
)
def list_my_tasks(
    service: TaskService = Depends(get_task_service),
) -> TaskListResponse:
    items = service.list_my_tasks()
    return TaskListResponse(items=items, total=len(items))
