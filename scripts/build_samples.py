"""生成 / 校验 3 组虚构样例的「输入活动 → 输出变量」文件。

用法：
    python scripts/build_samples.py            # 重新生成 samples/*.context.json
    python scripts/build_samples.py --check    # 只校验仓库里的样例是否与组装器一致（CI 用）

样例输入在 `fixtures/events/`（活动模块接口桩的数据源），输出落在 `samples/`。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # 允许 `python scripts/build_samples.py` 直接运行
    sys.path.insert(0, str(ROOT))

from app.config import Settings  # noqa: E402
from app.runtime import build_builder  # noqa: E402

SAMPLES: dict[str, str] = {
    "evt_1001": "evt_1001.context.json",
    "evt_1002": "evt_1002.context.json",
    "evt_1003": "evt_1003.context.json",
}


def render_all() -> dict[str, dict]:
    builder = build_builder(Settings())
    return {event_id: builder.build(event_id) for event_id in SAMPLES}


def main(argv: list[str]) -> int:
    rendered = render_all()
    samples_dir = ROOT / "samples"
    samples_dir.mkdir(exist_ok=True)
    check_only = "--check" in argv
    mismatch = 0
    for event_id, filename in SAMPLES.items():
        path = samples_dir / filename
        text = json.dumps(rendered[event_id], ensure_ascii=False, indent=2) + "\n"
        if check_only:
            current = path.read_text("utf-8") if path.exists() else ""
            if current != text:
                mismatch += 1
                print(f"❌ {filename} 与组装器输出不一致")
            else:
                print(f"✅ {filename}")
            continue
        path.write_text(text, "utf-8")
        print(f"✅ 写入 {path.relative_to(ROOT)}")
    if check_only:
        return 1 if mismatch else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
