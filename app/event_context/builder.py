"""活动上下文组装器：`EventContextBuilder.build(event_id) -> dict`。

设计要点（对应验收标准）：
1. 字段缺失 → 变量值「待确认」+ 记入 `missing_fields`（缺失即降级，绝不抛 500）；
2. CRM 只取行业分布（行业名 + 企业数），并做"企业名不得出现"的兜底扫描；
3. `fee_text` 由票务模块格式化后随活动详情下发，组装器**逐字透传**，不重算金额或折扣；
4. 文本按模板 max_len 截断，被截断的字段记入 `truncated_fields`；
5. 上游接口失败只影响对应变量（`degraded_sources` 标注），组装器本身无状态、可多实例并发。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any, Callable

from ..integrations.protocols import CrmPort, EventModulePort
from .errors import EventNotFoundError, IntegrationError
from .formatting import format_datetime, parse_datetime, subtract_months
from .guard import ensure_allowed_keys, ensure_no_company_names
from .models import EventContext, IndustryCountOut, PastStatsOut, SpeakerOut
from .templates import (
    INDUSTRY_NAME_MAX_LEN,
    MAX_LEN,
    MISSING_PLACEHOLDER,
    SIGNUP_LINK_PLACEHOLDER,
    SPEAKER_MAX_LEN,
    VARIABLE_ORDER,
    clip,
)

MISSING = MISSING_PLACEHOLDER
EVENT_TYPES = ("沙龙", "闭门会", "路演", "参访", "资源对接会")
SIGNUP_MODES = ("公开", "会员专享", "需审核")


class EventContextBuilder:
    """无状态组装器，可被 FastAPI 依赖注入后跨请求复用。"""

    def __init__(
        self,
        event_source: EventModulePort,
        crm_source: CrmPort,
        *,
        past_stats_window_months: int = 6,
    ) -> None:
        if past_stats_window_months <= 0:
            raise ValueError("past_stats_window_months must be positive")
        self._events = event_source
        self._crm = crm_source
        self._window_months = past_stats_window_months

    # ------------------------------------------------------------------ 对外
    def build(self, event_id: str) -> dict[str, Any]:
        event = self._events.get_event(str(event_id))
        if not isinstance(event, Mapping):
            raise IntegrationError("event", "event payload is not an object")
        if event.get("deleted_at"):
            raise EventNotFoundError(str(event_id))

        payload, company_names = self._assemble(str(event_id), event)
        # 硬边界：变量白名单 + 企业名单扫描。任何一条命中都说明契约被破坏，
        # 宁可直接 500 也不能把会员名单送进提示词。
        ensure_allowed_keys(payload)
        ensure_no_company_names(payload, company_names)
        return payload

    # ------------------------------------------------------------------ 内部
    def _assemble(
        self, event_id: str, event: Mapping[str, Any]
    ) -> tuple[dict[str, Any], list[str]]:
        missing: dict[str, None] = {}
        truncated: dict[str, None] = {}
        degraded: set[str] = set()

        def mark_missing(field: str) -> None:
            missing.setdefault(field, None)

        def mark_truncated(field: str) -> None:
            truncated.setdefault(field, None)

        def text_var(field: str, raw: Any) -> str:
            if raw is None:
                mark_missing(field)
                return MISSING
            text = str(raw).strip()
            if not text:
                mark_missing(field)
                return MISSING
            clipped, cut = clip(text, MAX_LEN.get(field, 500))
            if cut:
                mark_truncated(field)
            if not clipped.strip():
                mark_missing(field)
                return MISSING
            return clipped

        def time_var(field: str, raw: Any) -> str:
            formatted = format_datetime(raw if isinstance(raw, str) else None)
            if formatted is None:
                mark_missing(field)
                return MISSING
            clipped, cut = clip(formatted, MAX_LEN[field])
            if cut:
                mark_truncated(field)
            return clipped

        org_id = str(event.get("org_id") or "")
        site_id = str(event.get("site_id")) if event.get("site_id") else None

        event_title = text_var("event_title", event.get("title"))

        raw_type = str(event.get("event_type") or "").strip()
        if raw_type in EVENT_TYPES:
            event_type = text_var("event_type", raw_type)
        else:
            mark_missing("event_type")
            event_type = MISSING

        start_at = time_var("start_at", event.get("start_at"))
        end_at = time_var("end_at", event.get("end_at"))

        venue = event.get("venue")
        if isinstance(venue, Mapping):
            venue_name = text_var("venue_name", venue.get("name"))
        else:
            mark_missing("venue_name")
            venue_name = MISSING

        raw_capacity = event.get("capacity")
        if raw_capacity is None or str(raw_capacity).strip() == "":
            mark_missing("capacity")
            capacity: int | str = MISSING
        else:
            try:
                parsed_capacity = int(raw_capacity)
                if parsed_capacity < 0:
                    raise ValueError(raw_capacity)
                capacity = parsed_capacity
            except (TypeError, ValueError):
                mark_missing("capacity")
                capacity = MISSING

        raw_mode = str(event.get("signup_mode") or "").strip()
        if raw_mode in SIGNUP_MODES:
            signup_mode = text_var("signup_mode", raw_mode)
        else:
            mark_missing("signup_mode")
            signup_mode = MISSING

        fee_text = self._fee_text(event, mark_missing, mark_truncated)
        speakers = self._speakers(event, mark_missing, mark_truncated)
        target_industries, company_names = self._target_industries(
            org_id, mark_missing, mark_truncated, degraded
        )
        past_stats, past_stats_text = self._past_stats(
            event, event_type, mark_missing, mark_truncated, degraded
        )

        payload = EventContext(
            event_id=str(event.get("id") or event_id),
            org_id=org_id,
            site_id=site_id,
            event_title=event_title,
            event_type=event_type,
            start_at=start_at,
            end_at=end_at,
            venue_name=venue_name,
            capacity=capacity,
            signup_mode=signup_mode,
            fee_text=fee_text,
            speakers=speakers,
            target_industries=target_industries,
            past_stats=past_stats,
            past_stats_text=past_stats_text,
            signup_link_placeholder=SIGNUP_LINK_PLACEHOLDER,
            missing_fields=[f for f in VARIABLE_ORDER if f in missing],
            truncated_fields=[
                f for f in (*VARIABLE_ORDER, "past_stats_text") if f in truncated
            ],
            degraded_sources=sorted(degraded),
        ).model_dump(mode="json")
        return payload, company_names

    def _fee_text(
        self,
        event: Mapping[str, Any],
        mark_missing: Callable[[str], None],
        mark_truncated: Callable[[str], None],
    ) -> str:
        """费用文字逐字透传。

        票务未配置（ticket_config 为空、缺 fee_text）时填「待确认」，
        绝不由组装器或模型拼接金额、折算折扣。
        """
        config = event.get("ticket_config")
        raw = config.get("fee_text") if isinstance(config, Mapping) else None
        if raw is None or not str(raw).strip():
            mark_missing("fee_text")
            return MISSING
        text = str(raw)  # 不 strip、不改写：逐字引用
        clipped, cut = clip(text, MAX_LEN["fee_text"])
        if cut:
            mark_truncated("fee_text")
            return clipped
        return text

    def _speakers(
        self,
        event: Mapping[str, Any],
        mark_missing: Callable[[str], None],
        mark_truncated: Callable[[str], None],
    ) -> list[SpeakerOut] | str:
        raw = event.get("speakers")
        out: list[SpeakerOut] = []
        if isinstance(raw, Sequence) and not isinstance(raw, (str, bytes)):
            for item in raw:
                if not isinstance(item, Mapping):
                    continue
                name = str(item.get("name") or "").strip()
                title = str(item.get("title") or "").strip()
                org = str(item.get("org") or "").strip()
                if not (name or title or org):
                    continue
                fields: dict[str, str] = {}
                for key, value, limit in (
                    ("name", name, SPEAKER_MAX_LEN["name"]),
                    ("title", title, SPEAKER_MAX_LEN["title"]),
                    ("org", org, SPEAKER_MAX_LEN["org"]),
                ):
                    clipped, cut = clip(value or MISSING, limit)
                    if cut:
                        mark_truncated("speakers")
                    fields[key] = clipped or MISSING
                out.append(SpeakerOut(**fields))
        if not out:
            mark_missing("speakers")
            return MISSING
        return out

    def _target_industries(
        self,
        org_id: str,
        mark_missing: Callable[[str], None],
        mark_truncated: Callable[[str], None],
        degraded: set[str],
    ) -> tuple[list[IndustryCountOut] | str, list[str]]:
        try:
            distribution = self._crm.industry_distribution(org_id) or {}
        except IntegrationError:
            degraded.add("crm")
            mark_missing("target_industries")
            return MISSING, []

        company_names = [
            str(n).strip() for n in (distribution.get("company_names") or []) if str(n).strip()
        ]
        industries: list[dict[str, Any]] = []
        for item in distribution.get("industries") or []:
            if not isinstance(item, Mapping):
                continue
            industry = str(item.get("industry") or "").strip()
            raw_count = item.get("company_count")
            try:
                company_count = int(raw_count)
            except (TypeError, ValueError):
                continue
            if not industry or company_count <= 0:
                continue
            clipped, cut = clip(industry, INDUSTRY_NAME_MAX_LEN)
            if cut:
                mark_truncated("target_industries")
            industries.append({"industry": clipped, "company_count": company_count})

        if not industries:
            mark_missing("target_industries")
            return MISSING, company_names

        industries.sort(key=lambda r: (-r["company_count"], r["industry"]))
        return [IndustryCountOut(**row) for row in industries], company_names

    def _past_stats(
        self,
        event: Mapping[str, Any],
        event_type: str,
        mark_missing: Callable[[str], None],
        mark_truncated: Callable[[str], None],
        degraded: set[str],
    ) -> tuple[PastStatsOut | str, str]:
        if event_type == MISSING:
            mark_missing("past_stats")
            return MISSING, MISSING
        reference: datetime | None = parse_datetime(event.get("start_at"))
        if reference is None:
            mark_missing("past_stats")
            return MISSING, MISSING

        since = subtract_months(reference, self._window_months)
        try:
            rows = self._events.list_past_events(
                org_id=str(event.get("org_id") or ""),
                event_type=event_type,
                since=since,
                until=reference,
            )
        except IntegrationError:
            degraded.add("event_history")
            mark_missing("past_stats")
            return MISSING, MISSING

        usable: list[tuple[int, int]] = []
        for row in rows or []:
            if not isinstance(row, Mapping):
                continue
            if row.get("deleted_at"):
                continue
            started = parse_datetime(row.get("start_at"))
            if started is None or not (since <= started < reference):
                continue
            raw_signups, raw_attended = row.get("signup_count"), row.get("attended_count")
            if raw_signups is None or raw_attended is None:
                continue
            try:
                signups, attended = int(raw_signups), int(raw_attended)
            except (TypeError, ValueError):
                continue
            if signups < 0 or attended < 0:
                continue
            usable.append((signups, attended))

        if not usable:
            mark_missing("past_stats")
            return MISSING, MISSING

        total_signups = sum(s for s, _ in usable)
        total_attended = sum(a for _, a in usable)
        avg_signups = round(total_signups / len(usable), 1)
        attendance_rate = (
            min(round(total_attended / total_signups, 3), 1.0) if total_signups else 0.0
        )
        stats = PastStatsOut(
            window_months=self._window_months,
            event_count=len(usable),
            avg_signups=avg_signups,
            attendance_rate=attendance_rate,
        )
        text = (
            f"近 {self._window_months} 个月 {event_type} {len(usable)} 场："
            f"平均报名 {avg_signups:g} 人，到场率 {attendance_rate * 100:.1f}%"
        )
        clipped, cut = clip(text, MAX_LEN["past_stats_text"])
        if cut:
            mark_truncated("past_stats_text")
        return stats, clipped
