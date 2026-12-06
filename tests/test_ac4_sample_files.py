"""验收标准 4：3 组虚构样例的输出变量文件存在于仓库，且与组装器当前输出一致。"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SAMPLES_DIR = ROOT / "samples"
SAMPLE_FILES = sorted(SAMPLES_DIR.glob("*.context.json"))


def test_three_sample_output_files_exist():
    assert SAMPLES_DIR.is_dir(), "缺 samples/ 目录"
    assert len(SAMPLE_FILES) == 3, f"应有 3 组输出变量样例，实际 {len(SAMPLE_FILES)}"


def test_sample_files_are_valid_json_with_required_variables():
    required = {
        "event_id",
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
        "signup_link_placeholder",
        "missing_fields",
    }
    for path in SAMPLE_FILES:
        payload = json.loads(path.read_text("utf-8"))
        assert required <= set(payload), f"{path.name} 缺变量：{required - set(payload)}"
        assert payload["signup_link_placeholder"] == "{{signup_link}}"


def test_sample_outputs_match_current_builder(builder):
    for path in SAMPLE_FILES:
        expected = json.loads(path.read_text("utf-8"))
        assert builder.build(expected["event_id"]) == expected, f"{path.name} 与组装器输出不一致"


def test_sample_inputs_exist_and_are_distinct():
    inputs = sorted((ROOT / "fixtures" / "events").glob("*.json"))
    assert len(inputs) == 3, "应有 3 组虚构活动输入"
    event_ids = [json.loads(p.read_text("utf-8"))["id"] for p in inputs]
    assert len(set(event_ids)) == 3
