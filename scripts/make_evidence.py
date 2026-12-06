"""生成 evidence/：pytest 实跑、样例校验、真实 uvicorn 冒烟。

用法：python scripts/make_evidence.py
- 所有证据文件为 UTF-8、LF 换行；
- uvicorn 打完就停，端口确认释放后再退出，不留后台进程。
"""

from __future__ import annotations

import json
import os
import platform
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence"
EVIDENCE.mkdir(exist_ok=True)


def _write(name: str, text: str) -> None:
    path = EVIDENCE / name
    path.write_text(text, encoding="utf-8", newline="\n")
    print(f"✅ {path.relative_to(ROOT)} ({len(text)} chars)")


def _header(title: str) -> str:
    return (
        f"# ClawHunt #2396 · {title}\n"
        f"# 时间：{time.strftime('%Y-%m-%d %H:%M:%S')}\n"
        f"# 环境：{platform.platform()} / Python {platform.python_version()}\n"
        f"# 说明：活动模块与 CRM 均为本地接口桩（fixtures/），本机无外网依赖\n\n"
    )


def collect_tests() -> int:
    proc = subprocess.run(
        [sys.executable, "-m", "pytest"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    output = (proc.stdout or "") + (proc.stderr or "")
    summary = [line for line in output.splitlines() if " passed" in line]
    _write(
        "tests.txt",
        _header("单元测试（python -m pytest）")
        + "命令：python -m pytest\n\n"
        + output
        + ("\n" + summary[-1] if summary else ""),
    )
    return proc.returncode


def collect_samples() -> int:
    proc = subprocess.run(
        [sys.executable, "scripts/build_samples.py", "--check"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    _write(
        "samples-check.txt",
        _header("3 组虚构样例输出校验（python scripts/build_samples.py --check）")
        + "命令：python scripts/build_samples.py --check\n\n"
        + (proc.stdout or "")
        + (proc.stderr or ""),
    )
    return proc.returncode


def _free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _port_open(port: int) -> bool:
    with socket.socket() as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def collect_api_smoke() -> int:
    import httpx

    port = _free_port()
    log_path = EVIDENCE / "_uvicorn.log"
    with log_path.open("w", encoding="utf-8") as log:
        server = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
            cwd=ROOT,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
    lines = [f"uvicorn app.main:app --host 127.0.0.1 --port {port}"]
    ok = True
    client = httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=5.0, trust_env=False)
    try:
        deadline = time.time() + 25
        ready = False
        while time.time() < deadline:
            try:
                if client.get("/healthz").status_code == 200:
                    ready = True
                    break
            except httpx.HTTPError:
                time.sleep(0.3)
        if not ready:
            lines.append("❌ /healthz 未在 25s 内就绪")
            ok = False
        else:
            health = client.get("/healthz")
            lines.append(f"GET /healthz -> {health.status_code} {health.text}")
            for event_id in ("evt_1001", "evt_1002", "evt_1003", "evt_missing"):
                response = client.get(f"/api/v1/events/{event_id}/context")
                lines.append(f"GET /api/v1/events/{event_id}/context -> {response.status_code}")
                if response.status_code == 200:
                    payload = response.json()
                    lines.append(
                        json.dumps(
                            {
                                "event_title": payload["event_title"],
                                "venue_name": payload["venue_name"],
                                "speakers": payload["speakers"] if isinstance(payload["speakers"], str) else f"{len(payload['speakers'])} 位",
                                "fee_text": payload["fee_text"],
                                "missing_fields": payload["missing_fields"],
                                "degraded_sources": payload["degraded_sources"],
                            },
                            ensure_ascii=False,
                            indent=2,
                        )
                    )
                else:
                    lines.append("  " + json.dumps(response.json(), ensure_ascii=False))
    finally:
        client.close()
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait(timeout=5)
    time.sleep(0.5)
    released = not _port_open(port)
    lines.append(f"\n端口 {port} 已释放：{released}")
    if not released:
        ok = False
    log_path.unlink(missing_ok=True)
    _write("api-smoke.txt", _header("真实 uvicorn 冒烟（回环地址，trust_env=False）") + "\n".join(lines))
    return 0 if ok else 1


def main() -> int:
    codes = [collect_tests(), collect_samples(), collect_api_smoke()]
    print(f"退出码：{codes}")
    return 0 if all(code == 0 for code in codes) else 1


if __name__ == "__main__":
    raise SystemExit(main())
