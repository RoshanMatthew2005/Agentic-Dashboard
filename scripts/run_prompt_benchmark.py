"""
Run all prompts from docs/PROMPT_BENCHMARK_100.md against POST /api/query.

Browser UI capture is impractical for 100 sequential LLM-heavy runs; this script
uses the same HTTP contract the dashboard uses (login + JWT + query) and writes
one JSON file per prompt plus summary.json.

Examples:
  python scripts/run_prompt_benchmark.py --dry-run
  python scripts/run_prompt_benchmark.py --limit 5
  python scripts/run_prompt_benchmark.py --base-url http://127.0.0.1:8000
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MARKDOWN = REPO_ROOT / "docs" / "PROMPT_BENCHMARK_100.md"
DEFAULT_OUT = REPO_ROOT / "benchmark_prompt_results"


def parse_benchmark_prompts(md_path: Path) -> dict[int, str]:
    """Extract prompts numbered 1–100 from markdown (lines like '12. Foo bar')."""
    text = md_path.read_text(encoding="utf-8")
    prompts: dict[int, str] = {}
    line_re = re.compile(r"^\s*(\d{1,3})\.\s+(.+)$")
    for line in text.splitlines():
        m = line_re.match(line)
        if not m:
            continue
        n = int(m.group(1))
        if 1 <= n <= 100:
            prompts[n] = m.group(2).strip()
    missing = [i for i in range(1, 101) if i not in prompts]
    if missing:
        raise ValueError(f"Missing prompts: {missing[:20]}{'...' if len(missing) > 20 else ''}")
    return prompts


def run_one(
    client: httpx.Client,
    base_url: str,
    token: str,
    session_id: str,
    index: int,
    prompt: str,
    request_timeout_s: float,
) -> dict[str, Any]:
    """POST /api/query and return a JSON-serializable result dict."""
    t0 = time.perf_counter()
    url = f"{base_url.rstrip('/')}/api/query"
    headers = {"Authorization": f"Bearer {token}"}
    payload = {"prompt": prompt, "session_id": session_id}
    row: dict[str, Any] = {
        "index": index,
        "prompt": prompt,
        "http_status": None,
        "elapsed_seconds": None,
        "run_id": None,
        "response_text": None,
        "follow_up": None,
        "widget_type": None,
        "insights_count": None,
        "duration_ms": None,
        "quality_summary": None,
        "errors": None,
        "error_message": None,
    }
    try:
        r = client.post(url, json=payload, headers=headers, timeout=request_timeout_s)
        row["http_status"] = r.status_code
        row["elapsed_seconds"] = round(time.perf_counter() - t0, 3)
        if r.status_code == 200:
            data = r.json()
            w = data.get("widget") or {}
            row["run_id"] = data.get("run_id")
            row["response_text"] = data.get("text")
            row["follow_up"] = data.get("follow_up")
            row["widget_type"] = w.get("type")
            insights = data.get("insights") or []
            row["insights_count"] = len(insights) if isinstance(insights, list) else None
            row["duration_ms"] = data.get("duration_ms")
            row["quality_summary"] = data.get("quality_summary")
        else:
            row["error_message"] = r.text[:8000]
    except Exception as exc:  # noqa: BLE001 — capture any transport/parsing failure
        row["http_status"] = row.get("http_status")
        row["elapsed_seconds"] = round(time.perf_counter() - t0, 3)
        row["error_message"] = f"{type(exc).__name__}: {exc}"
    return row


def login(client: httpx.Client, base_url: str, username: str, password: str) -> str:
    r = client.post(
        f"{base_url.rstrip('/')}/api/auth/login",
        json={"username": username, "password": password},
        timeout=60.0,
    )
    if r.status_code != 200:
        raise RuntimeError(f"Login failed HTTP {r.status_code}: {r.text[:2000]}")
    data = r.json()
    token = data.get("access_token")
    if not token:
        raise RuntimeError("Login response missing access_token")
    return token


def default_base_url() -> str:
    return os.getenv("BENCHMARK_BASE_URL", "http://127.0.0.1:8000")


def main() -> int:
    p = argparse.ArgumentParser(description="Run PROMPT_BENCHMARK_100 prompts via API")
    p.add_argument(
        "--markdown",
        type=Path,
        default=DEFAULT_MARKDOWN,
        help="Path to PROMPT_BENCHMARK_100.md",
    )
    p.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUT,
        help="Directory for per-prompt JSON + summary.json",
    )
    p.add_argument(
        "--base-url",
        default=default_base_url(),
        help="API base URL (default: env BENCHMARK_BASE_URL or http://127.0.0.1:8000)",
    )
    p.add_argument(
        "--username",
        default="admin1",
        help="Seed user for JWT (default admin1 — full RBAC for benchmark)",
    )
    p.add_argument("--password", default="password123", help="Login password")
    p.add_argument("--session-id", default="", help="Fixed session_id (default: new UUID per run)")
    p.add_argument(
        "--timeout",
        type=float,
        default=600.0,
        help="Per-query HTTP timeout in seconds (default 600)",
    )
    p.add_argument("--limit", type=int, default=0, help="Only run first N prompts (1–100)")
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="Parse prompts and print count; no HTTP requests",
    )
    args = p.parse_args()

    prompts = parse_benchmark_prompts(args.markdown)
    indices = list(range(1, 101))
    if args.limit and args.limit > 0:
        indices = [i for i in indices if i <= args.limit]

    if args.dry_run:
        print(f"Would run {len(indices)} prompts from {args.markdown}")
        print(f"Example [1]: {prompts[1][:80]}...")
        return 0

    args.output_dir.mkdir(parents=True, exist_ok=True)
    session_id = args.session_id.strip() or str(uuid.uuid4())

    started = datetime.now(timezone.utc).isoformat()
    summary_ok = 0
    summary_fail = 0

    with httpx.Client(follow_redirects=True) as client:
        token = login(client, args.base_url, args.username, args.password)

        for i in indices:
            pr = prompts[i]
            row = run_one(
                client,
                args.base_url,
                token,
                session_id,
                i,
                pr,
                request_timeout_s=args.timeout,
            )
            out_path = args.output_dir / f"prompt_{i:03d}.json"
            out_path.write_text(json.dumps(row, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            ok = row.get("http_status") == 200 and not row.get("error_message")
            if ok:
                summary_ok += 1
            else:
                summary_fail += 1
            status = "OK" if ok else "FAIL"
            wt = row.get("widget_type") or "-"
            print(f"[{i:3d}/100] {status} http={row.get('http_status')} widget={wt} run_id={row.get('run_id')}")

    finished = datetime.now(timezone.utc).isoformat()
    summary = {
        "started_at": started,
        "finished_at": finished,
        "base_url": args.base_url,
        "username": args.username,
        "session_id": session_id,
        "markdown": str(args.markdown),
        "mode": "api_http",
        "note": (
            "Captured via POST /api/query (same as SPA). Browser MCP not used for bulk 100-run reliability."
        ),
        "total_ran": len(indices),
        "http_200_count": summary_ok,
        "failure_count": summary_fail,
        "per_prompt_files": "prompt_XXX.json",
    }
    (args.output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(
        f"\nDone. OK={summary_ok} FAIL={summary_fail} (of {len(indices)}). "
        f"Output: {args.output_dir}"
    )
    return 0 if summary_fail == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
