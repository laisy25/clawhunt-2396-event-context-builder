"""边界与降级：截断、时区、软删除、上游失败、统计窗口、确定性。"""

from __future__ import annotations

import json

import pytest

from app.event_context.builder import EventContextBuilder
from app.event_context.errors import EventNotFoundError, IntegrationError
from app.event_context.templates import MAX_LEN, MISSING_PLACEHOLDER
from app.integrations.crm import StubCrmClient
from app.integrations.stubs import StubEventModuleClient

from tests.conftest import FIXTURES

CRM = StubCrmClient(FIXTURES / "crm_industry_tags.json")


class _MappingEventSource:
    def __init__(self, events, history=()) -> None:
        self._events = {event["id"]: event for event in events}
        self._history = list(history)

    def get_event(self, event_id: str):
        event = self._events.get(event_id)
        if event is None or event.get("deleted_at"):
            raise EventNotFoundError(event_id)
        return event

    def list_past_events(self, *, org_id, event_type, since, until, limit=200):
        return [
            row
            for row in self._history
            if row["org_id"] == org_id and row["event_type"] == event_type
        ][:limit]


def _event(**overrides) -> dict:
    event = {
        "id": "evt_edge",
        "org_id": "org_demo_0001",
        "site_id": "site_hz_01",
        "title": "边界用例",
        "event_type": "沙龙",
        "start_at": "2026-03-14T14:00:00+08:00",
        "end_at": "2026-03-14T17:30:00+08:00",
        "venue": {"name": "云栖会客厅 · A 厅"},
        "capacity": 80,
        "signup_mode": "全球",
        "ticket_config": {"tiers": [{"name": "标准票", "fee_cents": 19900}], "fee_text": "标准票 ¥199/人"},
        "speakers": [{"name": "林砚舟", "title": "首席架构师", "org": "青桁科技（虚构）"}],
        "deleted_at": None,
    }
    event.update(overrides)
    return event


def _builder(source) -> EventContextBuilder:
    return EventContextBuilder(source, CRM)


def test_long_title_is_truncated_to_template_max_len():
    source = _MappingEventSource([_event(title="会员空间春季沙龙" * 20)])
    ctx = _builder(source).build("evt_edge")

    assert len(ctx["event_title"]) == MAX_LEN["event_title"]
    assert ctx["truncated_fields"] == ["event_title"]
    assert "event_title" not in ctx["missing_fields"]


def test_long_fee_text_is_truncated_and_flagged():
    source = _MappingEventSource([_event(ticket_config={"fee_text": "费用说明" * 40})])
    ctx = _builder(source).build("evt_edge")

    assert len(ctx["fee_text"]) == MAX_LEN["fee_text"]
    assert "fee_text" in ctx["truncated_fields"]


def test_unknown_type_mode_and_negative_capacity_degrade():
    source = _MappingEventSource([_event(event_type="论坛", signup_mode="内部", capacity=-1)])
    ctx = _builder(source).build("evt_edge")

    assert ctx["event_type"] == MISSING_PLACEHOLDER
    assert ctx["signup_mode"] == MISSING_PLACEHOLDER
    assert ctx["capacity"] == MISSING_PLACEHOLDER
    assert {"event_type", "signup_mode", "capacity"} <= set(ctx["missing_fields"])
    # 类型不确定时无法按"同类型"取历史统计，一并降级而不是瞎算
    assert ctx["past_stats"] == MISSING_PLACEHOLDER
    assert "past_stats" in ctx["missing_fields"]


def test_soft_deleted_event_is_treated_as_not_found():
    source = _MappingEventSource(
        [_event(deleted_at="2026-03-01T10:00:00+08:00")]
    )
    with pytest.raises(EventNotFoundError):
        _builder(source).build("evt_edge")


def test_unknown_event_id_raises_not_found(event_source):
    builder = EventContextBuilder(event_source, CRM)
    with pytest.raises(EventNotFoundError):
        builder.build("evt_missing")


def test_past_stats_window_excludes_old_deleted_other_org_and_incomplete(builder):
    ctx = builder.build("evt_1001")

    # 窗口 2025-09-14 ~ 2026-03-14：只算 4 场（6 月那场太旧、1 月那条软删除、
    # 2 月那条缺到场数、另一 org 的 500 人不参与）
    assert ctx["past_stats"] == {
        "window_months": 6,
        "event_count": 4,
        "avg_signups": 45.8,
        "attendance_rate": 0.842,
    }
    assert ctx["past_stats_text"] == "近 6 个月 沙龙 4 场：平均报名 45.8 人，到场率 84.2%"


def test_crm_failure_degrades_to_pending_fields():
    class _FailingCrm:
        def industry_distribution(self, org_id):
            raise IntegrationError("crm", "timeout")

    builder = EventContextBuilder(StubEventModuleClient(FIXTURES / "events"), _FailingCrm())
    ctx = builder.build("evt_1001")

    assert ctx["target_industries"] == MISSING_PLACEHOLDER
    assert ctx["missing_fields"] == ["target_industries"]
    assert ctx["degraded_sources"] == ["crm"]
    # 单个上游失败不能把整个上下文打掉
    assert ctx["event_title"] == "2026 春季会员沙龙：AI 落地与产业协同"


def test_event_history_failure_degrades_past_stats_only():
    class _FailingHistory(StubEventModuleClient):
        def list_past_events(self, **_kwargs):
            raise IntegrationError("event", "history timeout")

    builder = EventContextBuilder(_FailingHistory(FIXTURES / "events"), CRM)
    ctx = builder.build("evt_1001")

    assert ctx["past_stats"] == MISSING_PLACEHOLDER
    assert ctx["degraded_sources"] == ["event_history"]
    assert ctx["missing_fields"] == ["past_stats"]


def test_station_timezone_conversion():
    source = _MappingEventSource(
        [_event(start_at="2026-03-14T06:00:00Z", end_at="2026-03-14T09:30:00+00:00")]
    )
    ctx = _builder(source).build("evt_edge")

    assert ctx["start_at"] == "2026-03-14 14:00"
    assert ctx["end_at"] == "2026-03-14 17:30"


def test_speaker_without_title_keeps_list_and_marks_field_pending():
    source = _MappingEventSource([_event(speakers=[{"name": "苏未晚"}])])
    ctx = _builder(source).build("evt_edge")

    assert ctx["speakers"] == [{"name": "苏未晚", "title": MISSING_PLACEHOLDER, "org": MISSING_PLACEHOLDER}]
    assert "speakers" not in ctx["missing_fields"]


def test_build_is_deterministic_and_side_effect_free(builder):
    first = builder.build("evt_1001")
    second = builder.build("evt_1001")

    assert first == second
    assert json.dumps(first, ensure_ascii=False, sort_keys=True) == json.dumps(
        second, ensure_ascii=False, sort_keys=True
    )
