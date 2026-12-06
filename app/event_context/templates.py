"""模板变量契约：缺省占位符、字段白名单、各模板的 max_len。

`max_len` 按提示词模板的展示位给出：标题位一行、场地位一行、费用文字一行。
超出即截断，并记入 truncated_fields，供前端提示"变量被裁剪"，
避免模型把半截句子当成完整事实。
"""

from __future__ import annotations

MISSING_PLACEHOLDER = "待确认"
SIGNUP_LINK_PLACEHOLDER = "{{signup_link}}"

# 变量顺序即输出顺序，也是 missing_fields / truncated_fields 的排序依据
VARIABLE_ORDER = (
    "event_title",
    "event_type",
    "start_at",
    "end_at",
    "venue_name",
    "capacity",
    "signup_mode",
    "fee_text",
    "speakers",
    "target_industries",
    "past_stats",
)

# 模板 max_len（按 Unicode 字符数，不是字节数）
MAX_LEN = {
    "event_title": 60,
    "event_type": 12,
    "start_at": 20,
    "end_at": 20,
    "venue_name": 80,
    "signup_mode": 12,
    "fee_text": 120,
    "past_stats_text": 120,
}

SPEAKER_MAX_LEN = {"name": 40, "title": 40, "org": 60}
INDUSTRY_NAME_MAX_LEN = 24


def clip(value: str, max_len: int) -> tuple[str, bool]:
    """按字符数截断，返回 (文本, 是否被截断)。

    - 不做省略号补位：模板里已经有展示位，补 `…` 会占掉正文额度；
    - 逐码位切分，不会切坏代理对；不做 strip，保留上游原文以免改变逐字一致性。
    """
    if max_len <= 0:
        return "", bool(value)
    if len(value) <= max_len:
        return value, False
    return value[:max_len], True
