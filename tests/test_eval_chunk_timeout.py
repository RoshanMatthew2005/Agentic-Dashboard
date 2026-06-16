from __future__ import annotations

import asyncio

import pytest

from backend.eval.benchmark import BenchmarkCase
from scripts import run_eval_chunk


def _case() -> BenchmarkCase:
    return BenchmarkCase(
        id=108,
        prompt="bad debt total",
        role="admin",
        user_id=5,
        branch_id=None,
        expected_intent="kpi",
        expected_tables=["defaults"],
        expected_group_by=[],
        expected_metric_column="outstanding",
        expected_widget_type="kpi_card",
        expected_row_count_min=1,
        expected_row_count_max=1,
        expected_status="success",
        tier=4,
        tags=["timeout-test"],
    )


@pytest.mark.asyncio
async def test_run_case_in_subprocess_records_timeout_and_kills_child(monkeypatch, tmp_path):
    created: dict[str, object] = {}

    class HangingProcess:
        returncode = None

        def __init__(self) -> None:
            self.killed = False

        async def wait(self) -> int:
            if self.killed:
                self.returncode = -9
                return self.returncode
            await asyncio.sleep(3600)
            return 0

        def kill(self) -> None:
            self.killed = True

    async def fake_create_subprocess_exec(*args, **kwargs):
        proc = HangingProcess()
        created["proc"] = proc
        created["args"] = args
        return proc

    monkeypatch.setattr(
        run_eval_chunk.asyncio,
        "create_subprocess_exec",
        fake_create_subprocess_exec,
    )

    result = await run_eval_chunk._run_case_in_subprocess(
        _case(),
        timeout=0.01,
        output_dir=tmp_path,
        tag="day4_test",
    )

    assert result.id == 108
    assert result.pipeline_status == "runner_timeout"
    assert result.error == "Hard timed out after 0.01s"
    assert result.duration_ms >= 10
    assert created["proc"].killed is True
