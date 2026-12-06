"""运行期配置：只从环境变量读取，代码里不出现任何地址、密钥、客户名。

必需（真实联调时）：
- `EVENT_MODULE_BASE_URL`：活动模块根地址，留空则使用本地接口桩
- `CRM_BASE_URL`：CRM 根地址，留空则使用本地接口桩
可选：
- `INTERNAL_SERVICE_TOKEN`：服务间调用令牌（不要写进仓库）
- `INTEGRATION_TIMEOUT_SECONDS`（默认 2.0）
- `INTEGRATION_MAX_RETRIES`（默认 2）
- `PAST_STATS_WINDOW_MONTHS`（默认 6）
"""

from __future__ import annotations

import os
from dataclasses import dataclass


def _env_str(name: str, default: str = "") -> str:
    value = os.environ.get(name)
    return default if value is None else value.strip()


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be a number") from exc


@dataclass(frozen=True)
class Settings:
    event_module_base_url: str = ""
    crm_base_url: str = ""
    internal_service_token: str = ""
    integration_timeout_seconds: float = 2.0
    integration_max_retries: int = 2
    past_stats_window_months: int = 6

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            event_module_base_url=_env_str("EVENT_MODULE_BASE_URL"),
            crm_base_url=_env_str("CRM_BASE_URL"),
            internal_service_token=_env_str("INTERNAL_SERVICE_TOKEN"),
            integration_timeout_seconds=_env_float("INTEGRATION_TIMEOUT_SECONDS", 2.0),
            integration_max_retries=_env_int("INTEGRATION_MAX_RETRIES", 2),
            past_stats_window_months=_env_int("PAST_STATS_WINDOW_MONTHS", 6),
        )

    @property
    def use_live_upstream(self) -> bool:
        return bool(self.event_module_base_url and self.crm_base_url)
