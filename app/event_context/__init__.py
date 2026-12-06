"""会员空间平台 · 活动上下文组装器（EventContextBuilder）。

与模板的契约见 `app/event_context/models.py`，变量丢失时的降级规则见 builder 注释。
"""

from .builder import EventContextBuilder
from .errors import (
    CompanyNameLeakError,
    EventContextError,
    EventNotFoundError,
    IntegrationError,
    TicketConfigError,
)
from .models import EventContext, IndustryCountOut, PastStatsOut, SpeakerOut

__all__ = [
    "EventContextBuilder",
    "EventContext",
    "SpeakerOut",
    "IndustryCountOut",
    "PastStatsOut",
    "EventContextError",
    "EventNotFoundError",
    "IntegrationError",
    "TicketConfigError",
    "CompanyNameLeakError",
]
