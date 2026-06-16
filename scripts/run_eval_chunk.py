"""Run a resumable slice of the 200-prompt eval benchmark.

This is a small operational wrapper around ``backend.eval.runner`` for
environments where one long-running benchmark process may be stopped. It writes
results after every prompt so reruns resume from the last completed case.

Examples:
    python scripts/run_eval_chunk.py --start-id 1 --end-id 10
    python scripts/run_eval_chunk.py --combine
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
import time
from dataclasses import asdict
from pathlib import Path

import structlog

from backend.db.engines import dispose_engines, init_engines
from backend.eval.benchmark import BENCHMARK
from backend.eval.runner import _run_one, _write_report
from backend.eval.scorer import PromptScore, score_case
from backend.models.state import LoanState
from backend.services.cache import close_redis, init_redis
from backend.services.llm import close_llm_clients
from backend.services.schema_registry import discover_all_schemas


def _quiet_structlog() -> None:
    """Keep benchmark chunk output readable while preserving explicit prints."""
    structlog.configure(
        processors=[structlog.processors.JSONRenderer()],
        wrapper_class=structlog.make_filtering_bound_logger(logging.ERROR),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=False,
    )


def _chunk_path(output_dir: Path, tag: str, start_id: int, end_id: int) -> Path:
    return output_dir / f"{tag}_{start_id:03d}_{end_id:03d}.json"


def _load_chunk(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def _write_chunk(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = sorted(rows, key=lambda r: int(r["id"]))
    path.write_text(json.dumps(rows, indent=2), encoding="utf-8")


def _timeout_result(case, timeout: float, duration_ms: float | None = None) -> PromptScore:
    return score_case(
        case,
        LoanState(),
        "runner_timeout",
        duration_ms if duration_ms is not None else timeout * 1000,
        error=f"Hard timed out after {timeout:g}s",
    )


async def _run_single_case_worker(args: argparse.Namespace) -> None:
    case = next((c for c in BENCHMARK if c.id == args.single_id), None)
    if case is None:
        raise SystemExit(f"Unknown benchmark case id: {args.single_id}")

    await init_engines()
    try:
        try:
            await init_redis()
        except Exception:
            pass
        await discover_all_schemas()
        result = await _run_one(case, args.timeout)
    finally:
        await dispose_engines()
        try:
            await close_redis()
        except Exception:
            pass
        await close_llm_clients()

    output = Path(args.single_output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(asdict(result), indent=2), encoding="utf-8")


async def _run_case_in_subprocess(
    case,
    timeout: float,
    output_dir: Path,
    tag: str,
) -> PromptScore:
    """Run one prompt in a child process so test timeouts can kill hard hangs."""
    output_dir.mkdir(parents=True, exist_ok=True)
    single_output = output_dir / f".{tag}_{case.id:03d}.single.json"
    if single_output.exists():
        single_output.unlink()

    started = time.monotonic()
    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        str(Path(__file__).resolve()),
        "--single-id",
        str(case.id),
        "--single-output",
        str(single_output),
        "--timeout",
        str(timeout),
        "--tag",
        tag,
        "--output-dir",
        str(output_dir),
    )

    try:
        await asyncio.wait_for(proc.wait(), timeout=timeout)
    except asyncio.TimeoutError:
        proc.kill()
        try:
            await asyncio.wait_for(proc.wait(), timeout=5)
        except asyncio.TimeoutError:
            pass
        elapsed_ms = (time.monotonic() - started) * 1000
        floor_ms = timeout * 1000
        return _timeout_result(case, timeout, max(elapsed_ms, floor_ms))

    duration_ms = (time.monotonic() - started) * 1000
    if proc.returncode != 0:
        return score_case(
            case,
            LoanState(),
            "runner_error",
            duration_ms,
            error=f"Child process exited with code {proc.returncode}",
        )
    if not single_output.exists():
        return score_case(
            case,
            LoanState(),
            "runner_error",
            duration_ms,
            error="Child process did not write a result file",
        )

    return PromptScore(**json.loads(single_output.read_text(encoding="utf-8")))


async def run_chunk(args: argparse.Namespace) -> None:
    if args.start_id is None or args.end_id is None:
        raise SystemExit("--start-id and --end-id are required unless --combine is used")

    output_dir = Path(args.output_dir)
    chunk_file = _chunk_path(output_dir, args.tag, args.start_id, args.end_id)
    rows = _load_chunk(chunk_file)
    done_ids = {int(row["id"]) for row in rows}
    cases = [
        case
        for case in BENCHMARK
        if args.start_id <= case.id <= args.end_id and case.id not in done_ids
    ]

    print(
        f"Chunk {args.start_id}-{args.end_id}: "
        f"{len(done_ids)} done, {len(cases)} remaining",
        flush=True,
    )

    if args.in_process:
        await init_engines()
        try:
            await init_redis()
        except Exception:
            print("[warn] Redis unavailable - cache disabled", flush=True)
        await discover_all_schemas()

    try:
        for case in cases:
            if args.in_process:
                result = await _run_one(case, args.timeout)
                await close_llm_clients()
            else:
                result = await _run_case_in_subprocess(
                    case,
                    args.timeout,
                    Path(args.output_dir),
                    args.tag,
                )
            rows.append(asdict(result))
            _write_chunk(chunk_file, rows)
            print(
                f"  saved #{result.id} "
                f"PAS={result.pas:.2f} status={result.pipeline_status}",
                flush=True,
            )
    finally:
        if args.in_process:
            await dispose_engines()
            try:
                await close_redis()
            except Exception:
                pass
            await close_llm_clients()

    expected_count = args.end_id - args.start_id + 1
    if len(rows) == expected_count:
        report_path = (
            output_dir
            / f"{args.tag}_{args.start_id:03d}_{args.end_id:03d}_report.md"
        )
        _write_report(
            [PromptScore(**row) for row in sorted(rows, key=lambda r: int(r["id"]))],
            f"{args.tag}_{args.start_id:03d}_{args.end_id:03d}",
            report_path,
        )


async def run_parallel(args: argparse.Namespace) -> None:
    """Launch N child processes, each running a non-overlapping ID range, then combine."""
    n = args.parallel
    start = args.start_id or 1
    end = args.end_id or 200
    total = end - start + 1
    chunk_size = total // n
    remainder = total % n

    ranges: list[tuple[int, int]] = []
    cursor = start
    for i in range(n):
        size = chunk_size + (1 if i < remainder else 0)
        if size == 0:
            break
        ranges.append((cursor, cursor + size - 1))
        cursor += size

    print(
        f"Launching {len(ranges)} parallel workers: "
        + ", ".join(f"{s}-{e}" for s, e in ranges),
        flush=True,
    )

    procs = []
    for s, e in ranges:
        proc = await asyncio.create_subprocess_exec(
            sys.executable,
            str(Path(__file__).resolve()),
            "--start-id", str(s),
            "--end-id", str(e),
            "--tag", args.tag,
            "--output-dir", args.output_dir,
            "--timeout", str(args.timeout),
            "--in-process",
        )
        procs.append((s, e, proc))

    for s, e, proc in procs:
        code = await proc.wait()
        status = "OK" if code == 0 else f"EXIT {code}"
        print(f"  Worker {s}-{e} finished ({status})", flush=True)

    args.combine = True
    combine_chunks(args)


def combine_chunks(args: argparse.Namespace) -> None:
    output_dir = Path(args.output_dir)
    rows_by_id: dict[int, dict] = {}

    for path in sorted(output_dir.glob(f"{args.tag}_*.json")):
        for row in _load_chunk(path):
            rows_by_id[int(row["id"])] = row

    rows = [rows_by_id[key] for key in sorted(rows_by_id)]
    if not rows:
        raise SystemExit(f"No chunk JSON files found for tag '{args.tag}'")

    report_path = output_dir / f"{args.tag}_report.md"
    _write_report([PromptScore(**row) for row in rows], args.tag, report_path)

    avg_pas = sum(float(row["pas"]) for row in rows) / len(rows)
    passed = sum(1 for row in rows if float(row["pas"]) >= 0.8)
    print(
        f"Combined {len(rows)} prompts -> PAS={avg_pas:.3f}, "
        f"passed={passed}/{len(rows)}, report={report_path}",
        flush=True,
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run or combine resumable benchmark chunks."
    )
    parser.add_argument("--start-id", type=int, default=None)
    parser.add_argument("--end-id", type=int, default=None)
    parser.add_argument("--tag", default="day4_sql_self_correction")
    parser.add_argument("--output-dir", default="docs/eval")
    parser.add_argument("--timeout", type=float, default=180.0)
    parser.add_argument(
        "--in-process",
        action="store_true",
        help="Run prompts in the current process instead of killable child processes.",
    )
    parser.add_argument("--single-id", type=int, default=None, help=argparse.SUPPRESS)
    parser.add_argument("--single-output", default="", help=argparse.SUPPRESS)
    parser.add_argument(
        "--combine",
        action="store_true",
        help="Combine existing chunk JSON files into one report.",
    )
    parser.add_argument(
        "--parallel",
        type=int,
        default=0,
        help="Launch N parallel workers splitting the ID range evenly. Auto-combines on finish.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    _quiet_structlog()
    if args.single_id is not None:
        asyncio.run(_run_single_case_worker(args))
        return
    if args.combine:
        combine_chunks(args)
        return
    if args.parallel > 0:
        asyncio.run(run_parallel(args))
        return
    asyncio.run(run_chunk(args))


if __name__ == "__main__":
    main()
