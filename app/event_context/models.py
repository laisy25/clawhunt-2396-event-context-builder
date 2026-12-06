"""输出变量模型。

`extra="forbid"` 是有意的：新增字段必须先改这里，再由评审确认它不携带会员名单。
输出结构就是与模板的契约，不允许上游字段直通。
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from .templates import MISSING_PLACEHOLDER, SIGNUP_LINK_PLACEHOLDER


class SpeakerOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    title: str
    org: str


class IndustryCountOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    industry: str
    company_count: int = Field(ge=0)


class PastStatsOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    window_months: int = Field(gt=0)
    event_count: int = Field(ge=0)
    avg_signups: float = Field(ge=0)
    attendance_rate: float = Field(ge=0, le=1)


class EventContext(BaseModel):
    """模板变量集合。缺失值统一是字符串「待确认」。"""

    model_config = ConfigDict(extra="forbid")

    event_id: str
    org_id: str
    site_id: str | None = None

    event_title: str
    event_type: str
    start_at: str
    end_at: str
    venue_name: str
    capacity: int | str
    signup_mode: str
    fee_text: str
    speakers: list[SpeakerOut] | str
    target_industries: list[IndustryCountOut] | str
    past_stats: PastStatsOut | str
    past_stats_text: str

    signup_link_placeholder: str = SIGNUP_LINK_PLACEHOLDER
    missing_fields: list[str] = Field(default_factory=list)
    truncated_fields: list[str] = Field(default_factory=list)
    degraded_sources: list[str] = Field(default_factory=list)


MISSING = MISSING_PLACEHOLDER
