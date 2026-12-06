"""组装器的异常类型。

约定：
- 业务侧"字段没有值"不是异常，统一降级成 `待确认` 并记入 missing_fields；
- 只有"活动不存在 / 被软删除"是 404，上游接口不可用是降级（degraded_sources），
  不允许把上游抖动升级成 500，否则模板侧整页不可用。
"""

from __future__ import annotations


class EventContextError(Exception):
    """组装器根异常。"""


class EventNotFoundError(EventContextError):
    """活动不存在，或已被软删除（deleted_at 非空）。"""

    def __init__(self, event_id: str) -> None:
        super().__init__(f"event not found: {event_id}")
        self.event_id = event_id


class IntegrationError(EventContextError):
    """上游模块（活动、CRM、票务）调用失败。"""

    def __init__(self, source: str, detail: str) -> None:
        super().__init__(f"{source} integration failed: {detail}")
        self.source = source
        self.detail = detail


class TicketConfigError(IntegrationError):
    """票务配置缺档或无法格式化费用文字。"""

    def __init__(self, detail: str) -> None:
        super().__init__("ticketing", detail)


class CompanyNameLeakError(EventContextError):
    """输出变量里出现了会员企业名称——属于数据越界，必须硬失败。"""

    def __init__(self, leaked: str) -> None:
        super().__init__(f"member company name leaked into context: {leaked}")
        self.leaked = leaked
