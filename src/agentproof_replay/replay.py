"""Offline deterministic reconstruction of observable AgentProof workflow state."""

from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Final, Literal

from agentproof_core import (
    ApprovalState,
    EventOutcome,
    Finding,
    PolicyResult,
    SideEffect,
    WorkflowTrace,
)

_MAX_EVENTS: Final[int] = 10_000
_MAX_FINDINGS: Final[int] = 10_000


class ReplayInputError(ValueError):
    """Raised when replay inputs cannot be correlated without inventing evidence."""


@dataclass(frozen=True)
class SequenceNode:
    """A node representing exactly one observed Core event."""

    event_id: str
    sequence: int


@dataclass(frozen=True)
class SequenceEdge:
    """A deterministic observed sequence or declared parent relation."""

    source_event_id: str
    target_event_id: str
    kind: Literal["parent", "sequence"]


@dataclass(frozen=True)
class SequenceGraph:
    """A compact directed graph made exclusively of trace-backed nodes and edges."""

    nodes: tuple[SequenceNode, ...]
    edges: tuple[SequenceEdge, ...]

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-ready graph representation with stable ordering."""

        return {
            "nodes": [asdict(node) for node in self.nodes],
            "edges": [asdict(edge) for edge in self.edges],
        }


@dataclass(frozen=True)
class ReplaySnapshot:
    """Observed state after processing one event; no side effect is simulated."""

    event_id: str
    sequence: int
    outcome: str
    side_effect: str
    approval_state: str
    approval_satisfied: bool
    observed_event_ids: tuple[str, ...]
    succeeded_event_ids: tuple[str, ...]
    failed_event_ids: tuple[str, ...]
    blocked_event_ids: tuple[str, ...]
    cancelled_event_ids: tuple[str, ...]
    unknown_outcome_event_ids: tuple[str, ...]
    observed_tool_ids: tuple[str, ...]
    observed_capabilities: tuple[str, ...]
    observed_input_labels: tuple[str, ...]
    observed_output_labels: tuple[str, ...]
    approved_evidence_ids: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        """Return only typed, privacy-minimized observable state."""

        return asdict(self)


@dataclass(frozen=True)
class ReplayDiagnostic:
    """A replay observation that does not rewrite or invalidate Core source evidence."""

    code: str
    event_id: str
    message: str

    def to_dict(self) -> dict[str, str]:
        """Return a JSON-ready deterministic diagnostic."""

        return asdict(self)


@dataclass(frozen=True)
class ViolationPath:
    """Shortest observed root-to-terminal path for one supplied Core finding."""

    finding_id: str
    rule_id: str
    terminal_event_id: str
    shortest_event_ids: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-ready path without copying finding descriptions or raw tool content."""

        return asdict(self)


@dataclass(frozen=True)
class ReplayReport:
    """Complete deterministic replay evidence for one Core trace and optional PolicyResult."""

    trace_id: str
    trace_fingerprint: str
    replayed_at: datetime
    snapshots: tuple[ReplaySnapshot, ...]
    graph: SequenceGraph
    diagnostics: tuple[ReplayDiagnostic, ...]
    violation_paths: tuple[ViolationPath, ...] = ()

    def to_dict(self) -> dict[str, object]:
        """Return stable JSON-ready replay evidence with UTC timestamps."""

        return {
            "trace_id": self.trace_id,
            "trace_fingerprint": self.trace_fingerprint,
            "replayed_at": self.replayed_at.isoformat().replace("+00:00", "Z"),
            "snapshots": [snapshot.to_dict() for snapshot in self.snapshots],
            "graph": self.graph.to_dict(),
            "diagnostics": [diagnostic.to_dict() for diagnostic in self.diagnostics],
            "violation_paths": [path.to_dict() for path in self.violation_paths],
        }


def replay_trace(trace: WorkflowTrace, replayed_at: datetime) -> ReplayReport:
    """Replay a Core trace into snapshots and graph edges without executing anything."""

    timestamp = _utc_timestamp(replayed_at)
    if len(trace.events) > _MAX_EVENTS:
        raise ReplayInputError(f"Trace may not exceed {_MAX_EVENTS} events for offline replay.")
    graph = _build_graph(trace)
    snapshots, diagnostics = _build_snapshots(trace)
    return ReplayReport(
        trace_id=trace.trace_id,
        trace_fingerprint=trace.fingerprint(),
        replayed_at=timestamp,
        snapshots=tuple(snapshots),
        graph=graph,
        diagnostics=tuple(diagnostics),
    )


def replay_with_policy_result(
    trace: WorkflowTrace, policy_result: PolicyResult, replayed_at: datetime
) -> ReplayReport:
    """Replay a trace and attach deterministic shortest paths for validated Core findings."""

    _validate_policy_result(trace, policy_result)
    if len(policy_result.findings) > _MAX_FINDINGS:
        raise ReplayInputError(f"Policy result may not exceed {_MAX_FINDINGS} findings for replay.")
    base = replay_trace(trace, replayed_at)
    sequences = {event.event_id: event.sequence for event in trace.events}
    root = trace.events[0].event_id
    paths = tuple(
        _violation_path(finding, sequences, base.graph, root) for finding in policy_result.findings
    )
    return ReplayReport(
        trace_id=base.trace_id,
        trace_fingerprint=base.trace_fingerprint,
        replayed_at=base.replayed_at,
        snapshots=base.snapshots,
        graph=base.graph,
        diagnostics=base.diagnostics,
        violation_paths=paths,
    )


def shortest_path(
    graph: SequenceGraph, source_event_id: str, target_event_id: str
) -> tuple[str, ...]:
    """Return the deterministic fewest-edge observed path, or fail closed if unreachable."""

    node_ids = {node.event_id for node in graph.nodes}
    if source_event_id not in node_ids or target_event_id not in node_ids:
        raise ReplayInputError("Path endpoints must be observed graph node IDs.")
    if source_event_id == target_event_id:
        return (source_event_id,)
    sequence = {node.event_id: node.sequence for node in graph.nodes}
    neighbors: dict[str, list[SequenceEdge]] = {node_id: [] for node_id in node_ids}
    for edge in graph.edges:
        neighbors[edge.source_event_id].append(edge)
    for node_edges in neighbors.values():
        node_edges.sort(
            key=lambda edge: (0 if edge.kind == "parent" else 1, sequence[edge.target_event_id])
        )
    queue: deque[tuple[str, tuple[str, ...]]] = deque([(source_event_id, (source_event_id,))])
    visited = {source_event_id}
    while queue:
        current, path = queue.popleft()
        for edge in neighbors[current]:
            target = edge.target_event_id
            if target in visited:
                continue
            next_path = (*path, target)
            if target == target_event_id:
                return next_path
            visited.add(target)
            queue.append((target, next_path))
    raise ReplayInputError("No observed graph path exists between the supplied event IDs.")


def _build_graph(trace: WorkflowTrace) -> SequenceGraph:
    nodes = tuple(
        SequenceNode(event_id=event.event_id, sequence=event.sequence) for event in trace.events
    )
    edges: list[SequenceEdge] = []
    previous_event_id: str | None = None
    for event in trace.events:
        if event.parent_event_id is not None:
            edges.append(
                SequenceEdge(
                    source_event_id=event.parent_event_id,
                    target_event_id=event.event_id,
                    kind="parent",
                )
            )
        if previous_event_id is not None:
            edges.append(
                SequenceEdge(
                    source_event_id=previous_event_id,
                    target_event_id=event.event_id,
                    kind="sequence",
                )
            )
        previous_event_id = event.event_id
    return SequenceGraph(nodes=nodes, edges=tuple(edges))


def _build_snapshots(trace: WorkflowTrace) -> tuple[list[ReplaySnapshot], list[ReplayDiagnostic]]:
    observed_event_ids: list[str] = []
    outcome_ids: dict[EventOutcome, list[str]] = {outcome: [] for outcome in EventOutcome}
    tool_ids: list[str] = []
    capabilities: list[str] = []
    input_labels: list[str] = []
    output_labels: list[str] = []
    approved_evidence: list[str] = []
    snapshots: list[ReplaySnapshot] = []
    diagnostics: list[ReplayDiagnostic] = []
    for event in trace.events:
        observed_event_ids.append(event.event_id)
        outcome_ids[event.outcome].append(event.event_id)
        _append_unique(tool_ids, event.tool.tool_id)
        for capability in event.requested_capabilities:
            _append_unique(capabilities, capability)
        for label in event.input_labels:
            _append_unique(input_labels, label.value)
        for label in event.output_labels:
            _append_unique(output_labels, label.value)
        approval_satisfied = event.approval.state == ApprovalState.APPROVED
        if approval_satisfied:
            approval_id = event.approval.approval_id
            if approval_id is None:
                raise ReplayInputError("Core-approved evidence requires an approval_id.")
            _append_unique(approved_evidence, approval_id)
        if event.side_effect == SideEffect.IRREVERSIBLE and not approval_satisfied:
            diagnostics.append(
                ReplayDiagnostic(
                    code="unapproved_irreversible_action",
                    event_id=event.event_id,
                    message="An irreversible observed event lacks approved event-local evidence.",
                )
            )
        snapshots.append(
            ReplaySnapshot(
                event_id=event.event_id,
                sequence=event.sequence,
                outcome=event.outcome.value,
                side_effect=event.side_effect.value,
                approval_state=event.approval.state.value,
                approval_satisfied=approval_satisfied,
                observed_event_ids=tuple(observed_event_ids),
                succeeded_event_ids=tuple(outcome_ids[EventOutcome.SUCCEEDED]),
                failed_event_ids=tuple(outcome_ids[EventOutcome.FAILED]),
                blocked_event_ids=tuple(outcome_ids[EventOutcome.BLOCKED]),
                cancelled_event_ids=tuple(outcome_ids[EventOutcome.CANCELLED]),
                unknown_outcome_event_ids=tuple(outcome_ids[EventOutcome.UNKNOWN]),
                observed_tool_ids=tuple(tool_ids),
                observed_capabilities=tuple(capabilities),
                observed_input_labels=tuple(input_labels),
                observed_output_labels=tuple(output_labels),
                approved_evidence_ids=tuple(approved_evidence),
            )
        )
    return snapshots, diagnostics


def _violation_path(
    finding: Finding, sequences: dict[str, int], graph: SequenceGraph, root: str
) -> ViolationPath:
    try:
        terminal = max(finding.event_ids, key=lambda event_id: sequences[event_id])
    except KeyError as error:
        raise ReplayInputError("Finding references an event outside the supplied trace.") from error
    return ViolationPath(
        finding_id=finding.finding_id,
        rule_id=finding.rule_id,
        terminal_event_id=terminal,
        shortest_event_ids=shortest_path(graph, root, terminal),
    )


def _validate_policy_result(trace: WorkflowTrace, policy_result: PolicyResult) -> None:
    if policy_result.trace_id != trace.trace_id:
        raise ReplayInputError("Policy result trace_id must equal the replay trace_id.")
    if policy_result.trace_fingerprint != trace.fingerprint():
        raise ReplayInputError(
            "Policy result trace_fingerprint must equal the replay trace fingerprint."
        )
    trace_event_ids = {event.event_id for event in trace.events}
    for finding in policy_result.findings:
        if not set(finding.event_ids) <= trace_event_ids:
            raise ReplayInputError("Every finding event_id must be present in the replay trace.")


def _utc_timestamp(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ReplayInputError("replayed_at must include an explicit UTC offset.")
    return value.astimezone(timezone.utc)


def _append_unique(values: list[str], value: str) -> None:
    if value not in values:
        values.append(value)
