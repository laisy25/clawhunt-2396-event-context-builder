"""测试夹具：一律走接口桩（`Settings()` 空地址），不依赖外部环境变量与本机网络。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import Settings  # noqa: E402
from app.event_context.builder import EventContextBuilder  # noqa: E402
from app.integrations.crm import StubCrmClient  # noqa: E402
from app.integrations.stubs import StubEventModuleClient  # noqa: E402
from app.runtime import build_builder  # noqa: E402

FIXTURES = ROOT / "fixtures"


@pytest.fixture(scope="session")
def builder() -> EventContextBuilder:
    # 显式传 Settings()：即使机器上设置了 EVENT_MODULE_BASE_URL / CRM_BASE_URL，
    # 测试也必须打接口桩，避免把外网/内网状态带进断言。
    return build_builder(Settings())


@pytest.fixture(scope="session")
def crm_company_names() -> list[str]:
    payload = json.loads((FIXTURES / "crm_industry_tags.json").read_text("utf-8"))
    return [
        company["company_name"]
        for record in payload.values()
        for company in record.get("companies", [])
    ]


@pytest.fixture
def event_source() -> StubEventModuleClient:
    return StubEventModuleClient(FIXTURES / "events")


@pytest.fixture
def crm_source() -> StubCrmClient:
    return StubCrmClient(FIXTURES / "crm_industry_tags.json")


@pytest.fixture
def make_builder(event_source, crm_source):
    def _make(source=None, crm=None) -> EventContextBuilder:
        return EventContextBuilder(
            source or event_source,
            crm or crm_source,
            past_stats_window_months=6,
        )

    return _make
