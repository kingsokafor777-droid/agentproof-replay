from __future__ import annotations

import json
from pathlib import Path

from agentproof_replay.cli import main


def test_cli_replays_sealed_trace(capsys) -> None:
    trace_path = Path(__file__).parents[1] / "fixtures" / "approval-path.trace.json"

    assert main([str(trace_path), "--replayed-at", "2026-08-20T12:30:00Z"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["trace_id"] == "fixture.replay.approval-path"
    assert len(report["snapshots"]) == 5


def test_cli_reports_invalid_inputs(capsys, tmp_path: Path) -> None:
    missing = tmp_path / "missing.json"
    assert main([str(missing), "--replayed-at", "2026-08-20T12:30:00Z"]) == 2
    assert "INVALID:" in capsys.readouterr().err

    trace_path = Path(__file__).parents[1] / "fixtures" / "approval-path.trace.json"
    assert main([str(trace_path), "--replayed-at", "not-a-timestamp"]) == 2
    assert "INVALID:" in capsys.readouterr().err


def test_cli_correlates_a_policy_result(capsys, tmp_path: Path, policy_result) -> None:
    root = Path(__file__).parents[1]
    trace_path = root / "fixtures" / "approval-path.trace.json"
    result_path = tmp_path / "result.json"
    result_path.write_text(
        json.dumps(policy_result.model_dump(mode="json", exclude_none=True)), encoding="utf-8"
    )

    assert (
        main(
            [
                str(trace_path),
                "--policy-result",
                str(result_path),
                "--replayed-at",
                "2026-08-20T12:30:00Z",
            ]
        )
        == 0
    )
    report = json.loads(capsys.readouterr().out)
    assert report["violation_paths"][0]["terminal_event_id"] == "event.destroy.approved"
