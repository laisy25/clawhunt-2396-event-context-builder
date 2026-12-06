"""依赖装配：按环境变量决定用接口桩还是真实上游。"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from .config import Settings
from .event_context.builder import EventContextBuilder
from .integrations.crm import StubCrmClient
from .integrations.http_clients import HttpCrmClient, HttpEventModuleClient
from .integrations.stubs import StubEventModuleClient

FIXTURES_DIR = Path(__file__).resolve().parent.parent / "fixtures"


def build_builder(settings: Settings | None = None) -> EventContextBuilder:
    settings = settings or Settings.from_env()
    if settings.use_live_upstream:
        event_source = HttpEventModuleClient(
            settings.event_module_base_url,
            token=settings.internal_service_token,
            timeout_seconds=settings.integration_timeout_seconds,
            max_retries=settings.integration_max_retries,
        )
        crm_source = HttpCrmClient(
            settings.crm_base_url,
            token=settings.internal_service_token,
            timeout_seconds=settings.integration_timeout_seconds,
            max_retries=settings.integration_max_retries,
        )
    else:
        event_source = StubEventModuleClient(FIXTURES_DIR / "events")
        crm_source = StubCrmClient(FIXTURES_DIR / "crm_industry_tags.json")
    return EventContextBuilder(
        event_source,
        crm_source,
        past_stats_window_months=settings.past_stats_window_months,
    )


@lru_cache(maxsize=1)
def get_builder() -> EventContextBuilder:
    return build_builder()
