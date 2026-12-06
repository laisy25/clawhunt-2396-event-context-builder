"""展示层格式化。

两条硬规矩：
1. 金额只做"分 → 元"的显示拼接，绝不做加减、折扣、分摊；金额口径由票务模块决定。
   费用的最终文字由活动模块的票务服务生成（`fee_text`），组装器只原样透传；
   `format_fee_text` 是同一套口径的参照实现，供单元测试逐字比对。
2. 时间统一转成站点时区展示，避免模板里出现 `2026-03-14T14:00:00+08:00` 这类机器格式。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .errors import TicketConfigError

# 站点时区：私有化部署默认 UTC+8。若客户有多站点，按 site_id 从站点配置读取；
# 这里用固定偏移，避免 Windows 无 tzdata 时 zoneinfo 不可用。
try:  # pragma: no cover - 取决于运行环境是否带 tzdata
    from zoneinfo import ZoneInfo

    ORG_TZ = ZoneInfo("Asia/Shanghai")
except Exception:  # pragma: no cover
    ORG_TZ = timezone(timedelta(hours=8), name="Asia/Shanghai")


def format_yuan(cents: int) -> str:
    """分转元显示。整数元省略小数位，非整数保留两位，不做四舍五入。"""
    cents = int(cents)
    if cents % 100 == 0:
        return f"¥{cents // 100}"
    return f"¥{cents // 100}.{cents % 100:02d}"


def format_fee_text(ticket_config: dict | None) -> str:
    """按票务配置生成费用文字（票务模块口径的参照实现）。

    例：`标准票 ¥199/人 · 会员票免费`
    配置缺档或档位为空时抛 TicketConfigError——组装器不会自己去拼费用。
    """
    tiers = (ticket_config or {}).get("tiers") or []
    parts: list[str] = []
    for tier in tiers:
        name = str(tier.get("name") or "").strip() or "票价"
        fee_cents = tier.get("fee_cents")
        if fee_cents is None:
            raise TicketConfigError(f"tier {name} missing fee_cents")
        fee_cents = int(fee_cents)
        if fee_cents < 0:
            raise TicketConfigError(f"tier {name} has negative fee_cents")
        parts.append(f"{name}免费" if fee_cents == 0 else f"{name} {format_yuan(fee_cents)}/人")
    if not parts:
        raise TicketConfigError("ticket_config.tiers is empty")
    return " · ".join(parts)


def format_datetime(value: str | None) -> str | None:
    """ISO8601 → `YYYY-MM-DD HH:MM`（站点时区）。解析失败返回 None，由调用方记缺失。"""
    if value in (None, ""):
        return None
    raw = str(value).strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ORG_TZ)
    return dt.astimezone(ORG_TZ).strftime("%Y-%m-%d %H:%M")


def parse_datetime(value: str | None) -> datetime | None:
    if value in (None, ""):
        return None
    raw = str(value).strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ORG_TZ)
    return dt


def subtract_months(moment: datetime, months: int) -> datetime:
    """按自然月回退，日超出目标月天数时钳到月末（如 5-31 回退 3 个月 → 2-28）。"""
    year = moment.year
    month = moment.month - months
    while month <= 0:
        month += 12
        year -= 1
    day = min(moment.day, _days_in_month(year, month))
    return moment.replace(year=year, month=month, day=day)


def _days_in_month(year: int, month: int) -> int:
    if month == 12:
        nxt = datetime(year + 1, 1, 1)
    else:
        nxt = datetime(year, month + 1, 1)
    return (nxt - datetime(year, month, 1)).days
