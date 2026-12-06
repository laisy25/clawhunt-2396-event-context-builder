"""活动模块接口桩：读 `fixtures/events/*.json`，行为与真实接口保持一致。

对接点（换成真实实现时按这张表改）：
- `GET  {EVENT_MODULE_BASE_URL}/api/v1/events/{event_id}`                  → get_event
- `GET  {EVENT_MODULE_BASE_URL}/api/v1/events?org_id=&event_type=&start_from=&start_to=&status=finished`
                                                                          → list_past_events
- 票务：活动详情里的 `ticket_config.fee_text` 由活动模块的票务服务格式化后下发，
  组装器原样引用；接口桩在这里调用 `format_fee_text` 模拟票务服务的输出。
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping, Sequence

from ..event_context.errors import EventNotFoundError, IntegrationError
from ..event_context.formatting import format_fee_text, parse_datetime


class StubEventModuleClient:
    def __init__(self, events_dir: str | Path, history_path: str | Path | None = None) -> None:
        self._events_dir = Path(events_dir)
        self._history_path = (
            Path(history_path) if history_path is not None else self._events_dir.parent / "event_history.json"
        )

    # ---- 活动详情 -------------------------------------------------------
    def get_event(self, event_id: str) -> Mapping[str, Any]:
        for path in sorted(self._events_dir.glob("*.json")):
            try:
                payload = json.loads(path.read_text("utf-8"))
            except json.JSONDecodeError as exc:  # 桩数据坏了要显式失败，不能静默当缺失
                raise IntegrationError("event", f"fixture {path.name} is not valid json") from exc
            if str(payload.get("id")) != str(event_id):
                continue
            if payload.get("deleted_at"):
                raise EventNotFoundError(event_id)
            return self._with_fee_text(payload)
        raise EventNotFoundError(event_id)

    @staticmethod
    def _with_fee_text(payload: Mapping[str, Any]) -> Mapping[str, Any]:
        """模拟票务服务：按票务配置格式化 fee_text 后随活动详情下发。"""
        event = dict(payload)
        config = event.get("ticket_config")
        if isinstance(config, Mapping):
            config = dict(config)
            if not config.get("fee_text") and config.get("tiers"):
                config["fee_text"] = format_fee_text(config)
            event["ticket_config"] = config
        return event

    # ---- 历史活动 -------------------------------------------------------
    def list_past_events(
        self,
        *,
        org_id: str,
        event_type: str,
        since: datetime,
        until: datetime,
        limit: int = 200,
    ) -> Sequence[Mapping[str, Any]]:
        if not self._history_path.exists():
            return []
        try:
            rows = json.loads(self._history_path.read_text("utf-8"))
        except json.JSONDecodeError as exc:
            raise IntegrationError("event", "event_history.json is not valid json") from exc
        if not isinstance(rows, list):
            raise IntegrationError("event", "event_history.json must be a list")

        out: list[Mapping[str, Any]] = []
        for row in rows:
            if not isinstance(row, Mapping):
                continue
            if str(row.get("org_id")) != str(org_id):
                continue
            if str(row.get("event_type")) != str(event_type):
                continue
            if row.get("deleted_at"):
                continue
            started = parse_datetime(row.get("start_at"))
            if started is None or not (since <= started < until):
                continue
            out.append(row)
        out.sort(key=lambda r: str(r.get("start_at")))
        return out[: int(limit)]
