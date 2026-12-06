"""验收标准 2：输出变量中不含任何会员企业名称（含"去掉法律后缀的核心名"）。"""

from __future__ import annotations

import json

import pytest

from app.event_context.errors import CompanyNameLeakError
from app.event_context.guard import ALLOWED_VARIABLES, ensure_allowed_keys, ensure_no_company_names

EVENT_IDS = ("evt_1001", "evt_1002", "evt_1003")


def _core_name(name: str) -> str:
    for suffix in ("股份有限公司", "有限责任公司", "有限公司"):
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return name


def test_output_variables_contain_no_member_company_names(builder, crm_company_names):
    assert len(crm_company_names) >= 5, "样例 CRM 里必须有足够的企业名才能证明扫描有效"

    for event_id in EVENT_IDS:
        rendered = json.dumps(builder.build(event_id), ensure_ascii=False)
        for name in crm_company_names:
            assert name not in rendered, f"{event_id} 的输出里出现了会员企业名：{name}"
            assert _core_name(name) not in rendered, f"{event_id} 的输出里出现了企业核心名：{_core_name(name)}"


def test_industry_distribution_is_counts_only(builder):
    ctx = builder.build("evt_1001")

    assert isinstance(ctx["target_industries"], list)
    for row in ctx["target_industries"]:
        assert set(row) == {"industry", "company_count"}, "行业分布只允许行业名 + 企业数"
        assert isinstance(row["company_count"], int)
        assert row["company_count"] > 0


def test_context_keys_are_allowlisted(builder):
    for event_id in EVENT_IDS:
        assert set(builder.build(event_id)) <= ALLOWED_VARIABLES


def test_guard_rejects_company_name_leak():
    payload = {"venue_name": "宁波砺石精密制造有限公司", "event_title": "沙龙"}

    with pytest.raises(CompanyNameLeakError):
        ensure_no_company_names(payload, ["宁波砺石精密制造有限公司"])


def test_guard_rejects_core_name_leak():
    payload = {"speakers": [{"name": "张三", "title": "总监", "org": "宁波砺石精密制造"}]}

    with pytest.raises(CompanyNameLeakError):
        ensure_no_company_names(payload, ["宁波砺石精密制造有限公司"])


def test_guard_rejects_unexpected_variable():
    with pytest.raises(CompanyNameLeakError):
        ensure_allowed_keys({"company_list": ["宁波砺石精密制造有限公司"]})
