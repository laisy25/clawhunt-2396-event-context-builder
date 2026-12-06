"""上游模块集成层：真实 HTTP 客户端 + 本地接口桩。"""

from .crm import StubCrmClient
from .http_clients import HttpCrmClient, HttpEventModuleClient
from .protocols import CrmPort, EventModulePort
from .stubs import StubEventModuleClient

__all__ = [
    "CrmPort",
    "EventModulePort",
    "StubCrmClient",
    "StubEventModuleClient",
    "HttpCrmClient",
    "HttpEventModuleClient",
]
