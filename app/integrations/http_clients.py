"""真实上游的 HTTP 客户端（接口桩之上的替换实现）。

- 超时：`INTEGRATION_TIMEOUT_SECONDS`，连接与读取都设；
- 重试：仅对连接错误、超时、429/5xx 重试 `INTEGRATION_MAX_RETRIES` 次，指数退避（0.2s、0.4s…）；
- 幂等：组装器只读，重试安全；不做写操作；
- 失败：统一抛 `IntegrationError(source, detail)`，由组装器降级成「待确认」，
  不把上游抖动变成 500；
- 鉴权：`INTERNAL_SERVICE_TOKEN` 走请求头，令牌只从环境变量读。

对接点（与活动/CRM 团队约定）：
- `GET {EVENT_MODULE_BASE_URL}/api/v1/events/{event_id}`
- `GET {EVENT_MODULE_BASE_URL}/api/v1/events`（query: org_id, event_type, start_from, start_to, status=finished, limit）
- `GET {CRM_BASE_URL}/api/v1/tags/industry-distribution`（query: org_id）
"""

from __future__ import annotations

import time
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any

import httpx

from ..event_context.errors import EventNotFoundError, IntegrationError


class _BaseHttpClient:
    def __init__(
        self,
        base_url: str,
        *,
        token: str = "",
        timeout_seconds: float = 2.0,
        max_retries: int = 2,
        transport: httpx.BaseTransport | None = None,
        sleep: Any = time.sleep,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._token = token
        self._max_retries = max(0, int(max_retries))
        self._sleep = sleep
        self._client = httpx.Client(
            base_url=self._base_url,
            timeout=httpx.Timeout(timeout_seconds),
            headers={"Accept": "application/json", **({"X-Service-Token": token} if token else {})},
            transport=transport,
        )

    def close(self) -> None:  # pragma: no cover - 生命周期由调用方管理
        self._client.close()

    def _get(self, path: str, *, params: Mapping[str, Any] | None = None) -> Any:
        last_error = "unknown"
        for attempt in range(self._max_retries + 1):
            try:
                response = self._client.get(path, params=params)
            except httpx.TimeoutException:
                last_error = "timeout"
            except httpx.TransportError:
                last_error = "connection_error"
            else:
                if response.status_code == 404:
                    raise EventNotFoundError(str(params.get("event_id") if params else path))
                if response.status_code in (429, 500, 502, 503, 504):
                    last_error = f"http_{response.status_code}"
                elif response.status_code >= 400:
                    raise IntegrationError(
                        "upstream", f"{path} -> http_{response.status_code}"
                    )
                else:
                    try:
                        return response.json()
                    except ValueError as exc:
                        raise IntegrationError("upstream", f"{path} returned non-json") from exc
            if attempt < self._max_retries:
                self._sleep(0.2 * (2**attempt))
        raise IntegrationError("upstream", f"{path} failed: {last_error}")


class HttpEventModuleClient(_BaseHttpClient):
    def get_event(self, event_id: str) -> Mapping[str, Any]:
        payload = self._get(f"/api/v1/events/{event_id}")
        if not isinstance(payload, Mapping):
            raise IntegrationError("event", "event payload is not an object")
        if payload.get("deleted_at"):
            raise EventNotFoundError(event_id)
        return payload

    def list_past_events(
        self,
        *,
        org_id: str,
        event_type: str,
        since: datetime,
        until: datetime,
        limit: int = 200,
    ) -> Sequence[Mapping[str, Any]]:
        payload = self._get(
            "/api/v1/events",
            params={
                "org_id": org_id,
                "event_type": event_type,
                "start_from": since.isoformat(),
                "start_to": until.isoformat(),
                "status": "finished",
                "limit": int(limit),
            },
        )
        items = payload.get("items") if isinstance(payload, Mapping) else payload
        if not isinstance(items, list):
            raise IntegrationError("event", "event list payload has no items")
        return [row for row in items if isinstance(row, Mapping)]


class HttpCrmClient(_BaseHttpClient):
    def industry_distribution(self, org_id: str) -> Mapping[str, Any]:
        payload = self._get(
            "/api/v1/tags/industry-distribution", params={"org_id": org_id}
        )
        if not isinstance(payload, Mapping):
            raise IntegrationError("crm", "crm payload is not an object")
        return payload
