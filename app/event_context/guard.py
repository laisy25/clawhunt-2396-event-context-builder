"""输出数据边界校验（数据主权要求的一部分）。

会员企业名单只允许留在 CRM 里。组装器给模型的只能是行业分布（行业名 + 企业数），
所以这里做两道机械校验，任何一道不过都硬失败，不降级、不打日志了事：

1. 变量白名单：输出 dict 的键必须都在 `ALLOWED_VARIABLES` 里（防止后来加字段把客户名单带出去）；
2. 企业名扫描：把输出里的所有字符串拼起来，逐个比对 CRM 给出的企业名（防止名字被塞进
   venue_name / speakers.org 之类的自由文本里）。真实 CRM 接口按契约不返回企业名，
   这道扫描是给"将来有人扩字段"留的兜底。
"""

from __future__ import annotations

from typing import Iterable, Mapping, Any

from .errors import CompanyNameLeakError
from .templates import VARIABLE_ORDER

ALLOWED_VARIABLES = frozenset(
    VARIABLE_ORDER
    + (
        "event_id",
        "org_id",
        "site_id",
        "past_stats_text",
        "signup_link_placeholder",
        "missing_fields",
        "truncated_fields",
        "degraded_sources",
    )
)


def ensure_allowed_keys(payload: Mapping[str, Any]) -> None:
    unexpected = sorted(set(payload) - ALLOWED_VARIABLES)
    if unexpected:
        raise CompanyNameLeakError(f"unexpected variable(s): {', '.join(unexpected)}")


def _iter_text(value: Any) -> Iterable[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, Mapping):
        for k, v in value.items():
            yield str(k)
            yield from _iter_text(v)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _iter_text(item)


def ensure_no_company_names(payload: Mapping[str, Any], company_names: Iterable[str]) -> None:
    """任何会员企业名出现在输出里即抛 CompanyNameLeakError。"""
    names = {str(n).strip() for n in company_names if str(n).strip()}
    if not names:
        return
    haystack = "\n".join(_iter_text(payload))
    for name in names:
        # 企业全名与去掉法律后缀的核心名都要拦（"宁波砺石精密制造有限公司" → "宁波砺石精密制造"）
        candidates = {name}
        for suffix in ("有限公司", "股份有限公司", "有限责任公司", "集团", "（虚构）", "(虚构)"):
            if name.endswith(suffix) and len(name) > len(suffix) + 2:
                candidates.add(name[: -len(suffix)])
        for candidate in candidates:
            if candidate and candidate in haystack:
                raise CompanyNameLeakError(candidate)
