"""pytest 全局配置：所有测试文件共享的 fixture 都放这里。

pytest 会自动发现并加载同目录下的 conftest.py，其中定义的 fixture
可以被任意测试文件使用，无需重复 import。

这里做两件事：
  1. 把项目根目录加进 sys.path，让测试能 import src.*
  2. 提供共享的 client fixture（TestClient 进程内测试 FastAPI）
"""
import os
import sys

import pytest

# 项目根目录 = tests 的上一级
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from fastapi.testclient import TestClient  # noqa: E402
from src.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    """模块级共享 fixture：整个测试模块共用一个 TestClient。

    scope="module" 表示每个测试模块只创建一次，而不是每个用例都新建，
    用于演示 fixture 的「复用 + 作用域」能力。
    """
    with TestClient(app) as c:
        yield c
