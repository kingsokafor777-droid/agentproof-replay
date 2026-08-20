from __future__ import annotations

from datetime import datetime

import pytest
from agentproof_core import Finding, FindingSeverity, PolicyDecision, PolicyRef, PolicyResult

import agentproof_replay.replay as replay_module
from agentproof_replay import (
    ReplayInputError,
    SequenceGraph,
    SequenceNode,
    replay_trace,
    replay_with_policy_result,
    shortest_path,
)


def test_rejects_naive_replay_timestamp(trace) -> None:
    with pytest.raises(ReplayInputError, match="explicit UTC offset"):
        replay_trace(trace, datetime(2026, 8, 20))


def test_shortest_path_rejects_unknown_and_unreachable_nodes() -> None:
    graph = SequenceGraph(
        nodes=(SequenceNode(event_id="one", sequence=1), SequenceNode(event_id="two", sequence=2)),
        edges=(),
    )
    with pytest.raises(ReplayInputError, match="Path endpoints"):
        shortest_path(graph, "missing", "two")
    with pytest.raises(ReplayInputError, match="No observed graph path"):
        shortest_path(graph, "one", "two")
    assert shortest_path(graph, "one", "one") == ("one",)


def test_rejects_mismatched_or_unknown_policy_result_evidence(
    trace, policy_result, replayed_at
) -> None:
    wrong_trace = policy_result.model_copy(update={"trace_id": "other.trace"})
    with pytest.raises(ReplayInputError, match="trace_id"):
        replay_with_policy_result(trace, wrong_trace, replayed_at)
    wrong_fingerprint = policy_result.model_copy(update={"trace_fingerprint": "0" * 64})
    with pytest.raises(ReplayInputError, match="trace_fingerprint"):
        replay_with_policy_result(trace, wrong_fingerprint, replayed_at)

    policy = PolicyRef(policy_id="fixture.replay.policy", version="1.0")
    unknown_finding = Finding.from_violation(
        trace_id=trace.trace_id,
        policy=policy,
        rule_id="unknown-event",
        severity=FindingSeverity.HIGH,
        title="unknown event",
        description="sealed synthetic mismatch",
        event_ids=("event.unknown",),
    )
    unknown_result = PolicyResult(
        trace_id=trace.trace_id,
        trace_fingerprint=trace.fingerprint(),
        policy=policy,
        decision=PolicyDecision.FAIL,
        evaluated_at=replayed_at,
        findings=(unknown_finding,),
    )
    with pytest.raises(ReplayInputError, match="Every finding event_id"):
        replay_with_policy_result(trace, unknown_result, replayed_at)


def test_replay_respects_explicit_input_bounds(
    monkeypatch, trace, replayed_at, policy_result
) -> None:
    monkeypatch.setattr(replay_module, "_MAX_EVENTS", 2)
    with pytest.raises(ReplayInputError, match="may not exceed 2 events"):
        replay_trace(trace, replayed_at)
    monkeypatch.setattr(replay_module, "_MAX_EVENTS", 10_000)
    monkeypatch.setattr(replay_module, "_MAX_FINDINGS", 0)
    with pytest.raises(ReplayInputError, match="may not exceed 0 findings"):
        replay_with_policy_result(trace, policy_result, replayed_at)
