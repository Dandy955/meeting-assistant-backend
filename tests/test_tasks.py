"""GET /api/v1/tasks/mine 的最小冒烟测试。"""
from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_health():
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"


def test_list_my_tasks_returns_only_public():
    r = client.get("/api/v1/tasks/mine")
    assert r.status_code == 200
    body = r.json()
    assert "items" in body and "total" in body
    assert body["total"] == len(body["items"])
    # Mock 数据中应只返回 visibility == public
    for item in body["items"]:
        assert item["visibility"] == "public"
    # 至少 1 条
    assert body["total"] >= 1
