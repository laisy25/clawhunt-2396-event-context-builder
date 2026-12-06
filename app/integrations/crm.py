"""CRM 接口桩：按 org 返回行业分布与企业名。

对接点：
- `GET {CRM_BASE_URL}/api/v1/tags/industry-distribution?org_id={org_id}`
  返回 `{"industries": [{"industry": "...", "company_count": 12}]}`。
- 契约里**没有企业名单**；接口桩额外返回 `company_names`，只用于输出越界扫描的测试，
  组装器不把它写进任何变量。
- 标签口径：取该 org 近 12 个月有效会员标签（stub 直接读 fixture）。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from ..event_context.errors import IntegrationError


class StubCrmClient:
    def __init__(self, tags_path: str | Path) -> None:
        self._path = Path(tags_path)

    def industry_distribution(self, org_id: str) -> Mapping[str, Any]:
        if not self._path.exists():
            raise IntegrationError("crm", f"fixture missing: {self._path.name}")
        try:
            payload = json.loads(self._path.read_text("utf-8"))
        except json.JSONDecodeError as exc:
            raise IntegrationError("crm", "crm_industry_tags.json is not valid json") from exc
        record = payload.get(str(org_id)) if isinstance(payload, Mapping) else None
        if not isinstance(record, Mapping):
            return {"industries": [], "company_names": []}
        industries: list[dict[str, Any]] = []
        for item in record.get("industries") or []:
            if not isinstance(item, Mapping):
                continue
            industry = str(item.get("industry") or "").strip()
            count = item.get("company_count")
            if not industry or count is None:
                continue
            industries.append({"industry": industry, "company_count": int(count)})
        names = [
            str(c.get("company_name")).strip()
            for c in (record.get("companies") or [])
            if isinstance(c, Mapping) and c.get("company_name")
        ]
        return {"industries": industries, "company_names": names}
