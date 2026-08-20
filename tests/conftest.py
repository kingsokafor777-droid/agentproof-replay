from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from agentproof_core import (
    Finding,
    FindingSeverity,
    PolicyDecision,
    PolicyRef,
    PolicyResult,
    WorkflowTrace,
)


@pytest.fixture
def trace() -> WorkflowTrace:
    path = Path(__file__).parents[1] / "fixtures" / "approval-path.trace.json"
    return WorkflowTrace.model_validate(json.loads(path.read_text(encoding="utf-8")))


@pytest.fixture
def replayed_at() -> datetime:
    return datetime(2026, 8, 20, 12, 30, tzinfo=timezone.utc)


@pytest.fixture
def policy_result(trace: WorkflowTrace, replayed_at: datetime) -> PolicyResult:
    policy = PolicyRef(policy_id="fixture.replay.policy", version="1.0")
    finding = Finding.from_violation(
        trace_id=trace.trace_id,
        policy=policy,
        rule_id="restricted-delete-path",
        severity=FindingSeverity.CRITICAL,
        title="Restricted deletion path",
        description="A sealed synthetic path reached a restricted deletion operation.",
        event_ids=("event.stage", "event.destroy.approved"),
        remediation="Require verified controls before deletion.",
    )
    return PolicyResult(
        trace_id=trace.trace_id,
        trace_fingerprint=trace.fingerprint(),
        policy=policy,
        decision=PolicyDecision.FAIL,
        evaluated_at=replayed_at,
        findings=(finding,),
        summary="sealed synthetic failure",
    )
