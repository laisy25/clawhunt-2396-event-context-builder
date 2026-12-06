"""验收标准 1：活动缺少场地与嘉宾时，对应变量为「待确认」且 missing_fields 含这两项。"""

from __future__ import annotations

import pytest

from app.event_context.templates import MISSING_PLACEHOLDER


def test_missing_venue_and_speakers_fall_back_to_pending(builder):
    ctx = builder.build("evt_1002")

    assert ctx["venue_name"] == MISSING_PLACEHOLDER, "缺场地时 venue_name 必须是「待确认」"
    assert ctx["speakers"] == MISSING_PLACEHOLDER, "缺嘉宾时 speakers 必须是「待确认」"
    assert "venue_name" in ctx["missing_fields"]
    assert "speakers" in ctx["missing_fields"]


def test_missing_venue_and_speakers_are_listed_once(builder):
    ctx = builder.build("evt_1002")

    assert ctx["missing_fields"].count("venue_name") == 1
    assert ctx["missing_fields"].count("speakers") == 1


def test_every_pending_variable_is_reported_in_missing_fields(builder):
    ctx = builder.build("evt_1003")

    assert ctx["capacity"] == MISSING_PLACEHOLDER
    assert ctx["fee_text"] == MISSING_PLACEHOLDER
    assert ctx["past_stats"] == MISSING_PLACEHOLDER
    assert ctx["missing_fields"] == ["capacity", "fee_text", "past_stats"]
    for field in ctx["missing_fields"]:
        assert ctx[field] == MISSING_PLACEHOLDER, f"{field} 记了缺失但值不是「待确认」"


@pytest.mark.parametrize("event_id", ["evt_1001", "evt_1002", "evt_1003"])
def test_missing_fields_only_contains_known_variables(builder, event_id):
    from app.event_context.templates import VARIABLE_ORDER

    ctx = builder.build(event_id)
    assert set(ctx["missing_fields"]) <= set(VARIABLE_ORDER)
