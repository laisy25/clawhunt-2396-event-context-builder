"""验收标准 3：fee_text 与票务配置的格式化结果逐字一致，且组装器不重算金额/折扣。"""

from __future__ import annotations

import json

from app.event_context.builder import EventContextBuilder
from app.event_context.formatting import format_fee_text
from app.integrations.crm import StubCrmClient

from tests.conftest import FIXTURES


class _SingleEventSource:
    """最小活动源：返回一个活动、无历史活动。"""

    def __init__(self, event: dict) -> None:
        self._event = event

    def get_event(self, event_id: str):
        if event_id != self._event["id"]:
            raise AssertionError(f"unexpected event id {event_id}")
        return self._event

    def list_past_events(self, **_kwargs):
        return []


def _complete_event(**overrides) -> dict:
    event = {
        "id": "evt_verbatim",
        "org_id": "org_demo_0001",
        "site_id": "site_hz_01",
        "title": "票务口径核对专场",
        "event_type": "沙龙",
        "start_at": "2026-06-01T14:00:00+08:00",
        "end_at": "2026-06-01T16:00:00+08:00",
        "venue": {"name": "云栖会客厅 · B 厅"},
        "capacity": 50,
        "signup_mode": "公开",
        "ticket_config": {
            "currency": "CNY",
            "tiers": [
                {"name": "标准票", "fee_cents": 19900},
                {"name": "会员票", "fee_cents": 0},
            ],
            "fee_text": "标准票 ¥199/人 · 会员票免费",
        },
        "speakers": [{"name": "林砚舟", "title": "首席架构师", "org": "青桁科技（虚构）"}],
        "deleted_at": None,
    }
    event.update(overrides)
    return event


def test_fee_text_equals_ticket_config_formatting(builder):
    ctx = builder.build("evt_1001")

    config = json.loads((FIXTURES / "events" / "evt-1001-salon.json").read_text("utf-8"))["ticket_config"]
    assert ctx["fee_text"] == format_fee_text(config)
    assert ctx["fee_text"] == "标准票 ¥199/人 · 会员票免费"


def test_fee_text_matches_ticket_service_output_byte_for_byte(builder):
    """活动模块下发的 fee_text 与组装器输出必须完全一致（含空格、全角符号）。"""
    event = _complete_event(
        ticket_config={
            "currency": "CNY",
            "tiers": [
                {"name": "早鸟票", "fee_cents": 15900},
                {"name": "现场票", "fee_cents": 23900},
            ],
            "fee_text": "早鸟票 ¥159/人（3 月 1 日前） · 现场票 ¥239/人，含茶歇",
        }
    )
    event_source = _SingleEventSource(event)
    builder = EventContextBuilder(event_source, StubCrmClient(FIXTURES / "crm_industry_tags.json"))

    ctx = builder.build("evt_verbatim")

    assert ctx["fee_text"] == event["ticket_config"]["fee_text"]
    # 反向证明：如果组装器自己按档位金额拼文案，就会丢掉"早鸟期限/含茶歇"这些票务侧说明，
    # 输出必然与票务原文不同——它没有这么做。
    assert ctx["fee_text"] != format_fee_text({"tiers": event["ticket_config"]["tiers"]})


def test_fee_text_is_never_recomputed_from_amounts():
    """故意让票务文案与档位金额"对不上"，组装器仍必须原样引用。"""
    event = _complete_event(
        ticket_config={
            "currency": "CNY",
            "tiers": [{"name": "标准票", "fee_cents": 10000}],
            "fee_text": "限时 8 折：¥80/人（原价 ¥100，优惠由票务系统计算）",
        }
    )
    builder = EventContextBuilder(
        _SingleEventSource(event), StubCrmClient(FIXTURES / "crm_industry_tags.json")
    )

    ctx = builder.build("evt_verbatim")

    assert ctx["fee_text"] == "限时 8 折：¥80/人（原价 ¥100，优惠由票务系统计算）"
    assert "¥100" not in json.dumps({k: v for k, v in ctx.items() if k != "fee_text"}, ensure_ascii=False)


def test_missing_ticket_config_is_pending_not_zero(builder):
    ctx = builder.build("evt_1003")

    assert ctx["fee_text"] == "待确认"
    assert "fee_text" in ctx["missing_fields"]
    # 不能因为票务没配就把费用写成 ¥0 或自己拼一句"免费"
    assert "免费" not in ctx["fee_text"]
