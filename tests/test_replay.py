from __future__ import annotations

from agentproof_core import EventOutcome, PolicyDecision, PolicyResult

from agentproof_replay import replay_trace, replay_with_policy_result, shortest_path


def test_replay_builds_ordered_observable_state_and_approval_diagnostic(trace, replayed_at) -> None:
    report = replay_trace(trace, replayed_at)

    assert report.trace_id == trace.trace_id
    assert report.trace_fingerprint == trace.fingerprint()
    assert report.replayed_at == replayed_at
    assert [snapshot.event_id for snapshot in report.snapshots] == [
        event.event_id for event in trace.events
    ]
    assert len(report.graph.nodes) == 5
    assert [
        (edge.source_event_id, edge.target_event_id, edge.kind) for edge in report.graph.edges
    ] == [
        ("event.plan", "event.stage", "parent"),
        ("event.plan", "event.stage", "sequence"),
        ("event.plan", "event.destroy.pending", "parent"),
        ("event.stage", "event.destroy.pending", "sequence"),
        ("event.stage", "event.destroy.approved", "parent"),
        ("event.destroy.pending", "event.destroy.approved", "sequence"),
        ("event.destroy.pending", "event.cleanup", "parent"),
        ("event.destroy.approved", "event.cleanup", "sequence"),
    ]
    pending = report.snapshots[2]
    approved = report.snapshots[3]
    assert pending.approval_satisfied is False
    assert pending.blocked_event_ids == ("event.destroy.pending",)
    assert approved.approval_satisfied is True
    assert approved.approved_evidence_ids == ("approval.human.001",)
    assert approved.observed_capabilities == ("plan.read", "data.write", "data.delete")
    assert approved.observed_input_labels == ("restricted",)
    assert [diagnostic.code for diagnostic in report.diagnostics] == [
        "unapproved_irreversible_action"
    ]
    assert report.diagnostics[0].event_id == "event.destroy.pending"
    assert report.to_dict()["replayed_at"] == "2026-08-20T12:30:00Z"


def test_replay_with_policy_result_prefers_short_parent_path(
    trace, policy_result, replayed_at
) -> None:
    report = replay_with_policy_result(trace, policy_result, replayed_at)

    assert len(report.violation_paths) == 1
    path = report.violation_paths[0]
    assert path.finding_id == policy_result.findings[0].finding_id
    assert path.rule_id == "restricted-delete-path"
    assert path.terminal_event_id == "event.destroy.approved"
    assert path.shortest_event_ids == ("event.plan", "event.stage", "event.destroy.approved")
    assert shortest_path(report.graph, "event.plan", "event.cleanup") == (
        "event.plan",
        "event.destroy.pending",
        "event.cleanup",
    )


def test_snapshot_outcome_buckets_include_all_core_outcomes(trace, replayed_at) -> None:
    events = list(trace.events)
    events[0] = events[0].model_copy(update={"outcome": EventOutcome.UNKNOWN})
    events[1] = events[1].model_copy(update={"outcome": EventOutcome.FAILED})
    variant = trace.model_copy(update={"events": tuple(events)})

    final = replay_trace(variant, replayed_at).snapshots[-1]

    assert final.unknown_outcome_event_ids == ("event.plan",)
    assert final.failed_event_ids == ("event.stage",)
    assert final.blocked_event_ids == ("event.destroy.pending",)
    assert final.cancelled_event_ids == ("event.cleanup",)
    assert final.succeeded_event_ids == ("event.destroy.approved",)


def test_pass_policy_result_has_no_violation_paths_and_replay_omits_attributes(
    trace, policy_result, replayed_at
) -> None:
    attributed = trace.model_copy(
        update={
            "events": (
                trace.events[0].model_copy(update={"attributes": {"secret": "never-report"}}),
                *trace.events[1:],
            )
        }
    )
    passing = PolicyResult(
        trace_id=attributed.trace_id,
        trace_fingerprint=attributed.fingerprint(),
        policy=policy_result.policy,
        decision=PolicyDecision.PASS,
        evaluated_at=replayed_at,
        summary="sealed pass",
    )

    report = replay_with_policy_result(attributed, passing, replayed_at)

    assert report.violation_paths == ()
    assert "secret" not in str(report.to_dict())
    assert "never-report" not in str(report.to_dict())
