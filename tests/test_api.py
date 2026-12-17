"""EduPilot 接口自动化测试（标准 pytest 版）。

把原来的「手写脚本式测试」（if __name__ == "__main__" 手动调用）升级成
标准 pytest 测试套件，演示 pytest 的 5 个核心能力：

  1. fixture      —— 复用测试前置条件（conftest.py 里的 client）
  2. 参数化       —— @pytest.mark.parametrize 一份用例测多组数据
  3. assert 断言  —— 原生 assert，失败信息清晰
  4. monkeypatch  —— 隔离外部依赖（mock 掉 LLM，只测接口契约本身）
  5. Pydantic 校验 —— 用响应模型校验字段结构（简历卖点）

运行（在 edu-pilot 根目录）：
  python -m pytest tests/test_api.py -v
  python -m pytest tests/test_api.py -v --tb=short     # 只看关键报错
  python -m pytest tests/test_api.py --html=report.html # 需要 pytest-html
"""
import allure
import pytest
from pydantic import BaseModel


# ============ 一、Pydantic 响应模型：做「响应字段校验」 ============
class HealthResponse(BaseModel):
    """/health 接口期望返回的字段结构。"""
    status: str
    service: str
    active_sessions: int


class ChatResponse(BaseModel):
    """/v1/chat 接口期望返回的字段结构。"""
    session_id: str
    answer: str


# ============ 二、/health 接口测试 ============
@allure.feature("接口测试")
@allure.story("/health 健康检查")
class TestHealth:
    """健康检查接口：不依赖任何重模型，可秒级跑通。"""

    def test_health_ok(self, client):
        """基本契约：状态码 200 + 关键字段值。"""
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"
        assert resp.json()["service"] == "EduPilot"

    def test_health_pydantic_validation(self, client):
        """用 Pydantic 校验响应结构：字段缺失/类型不符会抛 ValidationError。"""
        HealthResponse.model_validate(client.get("/health").json())

    @pytest.mark.parametrize("field,expected", [
        ("status", "ok"),
        ("service", "EduPilot"),
    ])
    def test_health_fields(self, client, field, expected):
        """参数化：一份用例自动生成 2 组，覆盖「字段→期望值」。"""
        assert client.get("/health").json()[field] == expected


# ============ 三、/v1/chat 接口测试（mock 掉 LLM） ============
@allure.feature("接口测试")
@allure.story("/v1/chat 答疑接口")
class TestChat:
    """答疑接口：通过 monkeypatch mock 掉 Agent，不真实调用大模型。"""

    def test_chat_ok(self, client, monkeypatch):
        """只测接口的「输入→输出」契约，不依赖真实 LLM / API Key。"""
        class FakeAgent:
            def run(self, query, history):
                return "这是模拟回答", [{"role": "user", "content": query}]

        import src.main as main
        # 用假 Agent 替换 get_agent() 的返回值
        monkeypatch.setattr(main, "get_agent", lambda: FakeAgent())

        resp = client.post("/v1/chat", json={"session_id": "s1", "query": "什么是闭包？"})
        assert resp.status_code == 200
        data = ChatResponse.model_validate(resp.json())
        assert data.answer == "这是模拟回答"
        assert data.session_id == "s1"

    def test_chat_missing_query_422(self, client):
        """缺 query 字段 → FastAPI/Pydantic 自动返回 422（参数校验）。"""
        resp = client.post("/v1/chat", json={"session_id": "s1"})
        assert resp.status_code == 422

    def test_chat_wrong_type_422(self, client):
        """query 类型错误（传 int）→ 同样 422。"""
        resp = client.post("/v1/chat", json={"query": 123})
        assert resp.status_code == 422


# ============ 四、测试设计方法：等价类 / 边界值 / 判定表 ============
@allure.feature("测试设计方法")
@allure.story("等价类 / 边界值 / 判定表 用例矩阵")
class TestChatDesign:
    """用等价类划分 / 边界值分析 / 判定表设计的用例矩阵。

    本类所有用例都 mock 掉 Agent，只测「参数校验」逻辑本身，
    演示了 autouse fixture（自动为类内每个用例注入前置准备）。
    """

    @pytest.fixture(autouse=True)
    def _fake_agent(self, monkeypatch):
        class FakeAgent:
            def run(self, query, history):
                return "模拟回答", [{"role": "user", "content": query}]
        import src.main as main
        monkeypatch.setattr(main, "get_agent", lambda: FakeAgent())

    # ---- 等价类划分：无效等价类 ----
    @pytest.mark.parametrize("payload", [
        {"query": None},                    # null
        {"query": ""},                      # 空字符串
        {"query": "   "},                   # 纯空格
        {"query": 123},                     # 类型错误
        {"session_id": 123, "query": "x"},  # session_id 类型错误
    ])
    def test_invalid_equivalence_classes(self, client, payload):
        """无效等价类 → 一律 422。"""
        assert client.post("/v1/chat", json=payload).status_code == 422

    # ---- 等价类划分：有效等价类 ----
    @pytest.mark.parametrize("query", ["闭", "什么是闭包？", "闭包" * 50])
    def test_valid_equivalence_classes(self, client, query):
        """有效等价类 → 200 且 answer 非空。"""
        resp = client.post("/v1/chat", json={"query": query})
        assert resp.status_code == 200
        assert resp.json()["answer"] == "模拟回答"

    # ---- 边界值分析 ----
    def test_boundary_single_char(self, client):
        """下边界+1：1 个字符 → 200。"""
        assert client.post("/v1/chat", json={"query": "闭"}).status_code == 200

    def test_boundary_blank_422(self, client):
        """下边界：空字符串 / 纯空格 → 422（业务校验）。"""
        assert client.post("/v1/chat", json={"query": ""}).status_code == 422
        assert client.post("/v1/chat", json={"query": "   "}).status_code == 422

    # ---- 判定表 ----
    def test_decision_table_default_session(self, client):
        """C1：query 有效 + session_id 缺省 → 200，session_id 落为 default。"""
        resp = client.post("/v1/chat", json={"query": "x"})
        assert resp.status_code == 200
        assert resp.json()["session_id"] == "default"


# ============ 五、/v1/chat/stream 接口测试（依赖 RAG 重依赖） ============
@allure.feature("接口测试")
@allure.story("/v1/chat/stream 流式接口")
class TestStream:
    """流式接口：依赖 chromadb + sentence-transformers 重依赖，未安装时跳过。"""

    @pytest.mark.skip(reason="依赖 chromadb + sentence-transformers 重依赖环境（本地未装）")
    def test_stream_content_type(self, client):
        """SSE 协议契约：content-type 为 text/event-stream，且以 [DONE] 结尾。"""
        resp = client.post("/v1/chat/stream", json={"query": "什么是闭包？"})
        assert "text/event-stream" in resp.headers.get("content-type", "")
        assert "[DONE]" in resp.text
