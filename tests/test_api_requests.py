"""EduPilot 接口测试（requests 版）：对「真实运行的 HTTP 服务」发请求。

和 TestClient 版（test_api.py）的区别 —— 这是面试常问点：
  - TestClient：进程内测试，不占端口、不走真实网络，适合 CI 快速回归
  - requests：对真实 HTTP 服务器发请求，走真实网络栈，适合端到端冒烟 / 验证线上服务

用法（两步）：
  1. 先启动服务：  python -m uvicorn src.main:app --port 8000
  2. 再跑本脚本：  python tests/test_api_requests.py
"""
import requests
from pydantic import BaseModel

BASE = "http://127.0.0.1:8000"


# ---------- Pydantic 响应模型（和 test_api.py 一致，复用校验逻辑） ----------
class HealthResponse(BaseModel):
    status: str
    service: str
    active_sessions: int


class ChatResponse(BaseModel):
    session_id: str
    answer: str


# ---------- 用例 ----------
def test_health():
    """健康检查：GET + 状态码 + Pydantic 字段校验。"""
    resp = requests.get(f"{BASE}/health", timeout=5)
    assert resp.status_code == 200
    data = HealthResponse.model_validate(resp.json())
    assert data.status == "ok"
    print(f"  ✅ /health → status={data.status}, service={data.service}")


def test_health_404():
    """不存在的路径 → 404。"""
    resp = requests.get(f"{BASE}/not-exist", timeout=5)
    assert resp.status_code == 404
    print("  ✅ 未知路径返回 404")


def test_chat_missing_query_422():
    """POST 缺 query 字段 → 422（FastAPI/Pydantic 参数校验）。"""
    resp = requests.post(f"{BASE}/v1/chat", json={"session_id": "x"}, timeout=5)
    assert resp.status_code == 422
    print("  ✅ 缺 query → 422 参数校验")


def test_chat_wrong_type_422():
    """query 传错类型（int）→ 422。"""
    resp = requests.post(f"{BASE}/v1/chat", json={"query": 123}, timeout=5)
    assert resp.status_code == 422
    print("  ✅ query 类型错误 → 422")


if __name__ == "__main__":
    print("开始 requests 接口测试（要求服务已启动）...")
    test_health()
    test_health_404()
    test_chat_missing_query_422()
    test_chat_wrong_type_422()
    print("\n🎉 requests 接口测试全部通过")
