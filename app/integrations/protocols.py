"""上游模块的端口定义（组装器只依赖这两个 Protocol）。

真实实现见 `app/integrations/http_clients.py`，接口桩见 `app/integrations/stubs.py`。
新增数据源时必须先在这里加方法，逼迫调用点显式声明"从哪个模块取什么字段"。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Mapping, Protocol, Sequence, runtime_checkable


@runtime_checkable
class EventModulePort(Protocol):
    """活动模块（含票务）。"""

    def get_event(self, event_id: str) -> Mapping[str, Any]:
        """返回单个活动。不存在或已软删除时抛 EventNotFoundError。"""

    def list_past_events(
        self,
        *,
        org_id: str,
        event_type: str,
        since: datetime,
        until: datetime,
        limit: int = 200,
    ) -> Sequence[Mapping[str, Any]]:
        """返回窗口内同 org、同类型的已结束活动（含 signup_count / attended_count）。"""


@runtime_checkable
class CrmPort(Protocol):
    """CRM 标签服务。"""

    def industry_distribution(self, org_id: str) -> Mapping[str, Any]:
        """返回 `{"industries": [{"industry", "company_count"}], "company_names": [...]}`。

        `company_names` 只用于输出越界扫描，不允许进入任何模板变量。
        """
