# AgentProof Replay Architecture

## Purpose

`agentproof-replay` deterministically reconstructs the observable state of a published
`agentproof-core` `WorkflowTrace`. It does not re-execute an agent, call a tool, contact a service,
emulate a model, infer missing facts, or alter evidence. It produces ordered replay snapshots, a
compact sequence graph, approval-state observations, and the shortest trace-backed path for every
Core finding.

The replayer is designed for regression evidence: a reviewer should be able to answer, from sealed
inputs alone, **which observed events led to a violation, what approval evidence was present at each
step, and whether there is a shorter observed causal path to the finding**.

## Inputs and outputs

| Input | Validation and use |
|---|---|
| `WorkflowTrace` | Required immutable ordered event sequence. Core has already validated contiguous sequences, unique event IDs, and backward-only parent references. |
| `PolicyResult` (optional) | Must reference the same `trace_id` and canonical trace fingerprint. Every finding event ID must be present in the trace. |
| Explicit replay timestamp | Required, timezone-aware, and normalized to UTC. Replay never reads system time. |

| Output | Meaning |
|---|---|
| `ReplayReport` | Trace fingerprint, timestamp, ordered snapshots, graph nodes/edges, approval observations, diagnostics, and violation paths. |
| `ReplaySnapshot` | State **after** one observed event; it does not claim a simulated side effect. |
| `SequenceGraph` | Nodes are observed events. Edges are deterministic `sequence` edges plus Core-valid explicit `parent` edges. |
| `ViolationPath` | The shortest observed route from graph root to a finding’s terminal event. |

## Replay state machine

Each snapshot is derived strictly from the next Core event. The state contains aggregate **observed**
facts only: completed event IDs, failed/blocked event IDs, tools observed, capabilities observed,
input/output labels observed, and active approved-evidence IDs.

```text
initial state = empty observed sets
for event in trace sequence order:
  add event_id and tool_id to observed sets
  add requested capabilities and labels to observed sets
  classify outcome as succeeded | failed | blocked | cancelled | unknown
  record only approval evidence already attached to the event
  create immutable snapshot after event
```

An approval state is an event-local observation, not a mutable cross-event authorization session.
`approved` contributes its `approval_id` to the snapshot’s observed approved-evidence set. `pending`,
`denied`, `expired`, and `not_required` do not. An irreversible event whose event-local approval is
not `approved` produces an explicit replay diagnostic, but replay does not invent a finding or
declare the source trace invalid. Policy is responsible for which condition is a violation.

## Sequence graph and shortest paths

The graph has one node per event and two edge kinds.

| Edge kind | Source → target | Weight | Purpose |
|---|---|---:|---|
| `sequence` | Prior event → current event | 1 | Preserves every observed chronological transition. |
| `parent` | `parent_event_id` → current event | 1 | Preserves declared trace lineage. |

Every event after the first has a sequence edge, so every node is reachable from the first event.
Paths are selected using breadth-first search with stable neighbor ordering: parent edges first,
then sequence edges, then target event sequence. This yields the fewest-edge observed path with a
deterministic tie break. A finding can refer to multiple event IDs; its terminal is the latest event
by sequence and the reported path is root-to-terminal. The path includes no synthetic action.

## Finding correlation rules

1. A supplied `PolicyResult.trace_id` must equal the trace ID.
2. Its `trace_fingerprint` must equal the trace’s canonical fingerprint.
3. Every finding must point only to observed event IDs.
4. Findings are emitted in their supplied stable order; paths are ordered by finding order.
5. The `shortest_event_ids` payload always starts with the trace’s first observed event and ends at
   the finding terminal event. No findings means no violation paths.

Input identity errors fail closed as `ReplayInputError`; they never turn into a report that appears
verified. A valid PolicyResult with a pass, not-applicable, or error decision has no violation paths.

## Privacy and security boundary

Replay reads only typed Core fields. It does not copy `ToolCall.attributes`, raw prompts, tool
arguments/results, response bodies, headers, tokens, credentials, arbitrary metadata, or external
schemas into snapshots, graph nodes, diagnostics, or paths. Tool IDs, actor kinds, enum outcomes,
side effects, Core labels, requested capability identifiers, event IDs, and approval identifiers are
the only reported event facts.

No recursion, dynamic expression evaluation, file inclusion, network access, policy runtime, graph
database, background worker, or user-controlled code is supported. Limits cap event count, graph
edges, input findings, labels/capabilities summarized per snapshot, and path length.

## Public API

| Symbol | Responsibility |
|---|---|
| `replay_trace` | Deterministically rebuilds snapshots, graph, and approval diagnostics. |
| `replay_with_policy_result` | Adds fail-closed PolicyResult identity checks and finding paths. |
| `shortest_path` | Returns one deterministic observed event-ID path within a `SequenceGraph`. |
| `ReplayInputError` | Signals invalid/ambiguous replay inputs; callers must not treat it as a successful replay. |

## Release acceptance criteria

1. Equivalent inputs and timestamp yield byte-for-byte equivalent report data.
2. Snapshot and graph ordering is Core trace order; no synthetic events or edges exist.
3. Approved evidence is observed only when the same event carries `approved` state; approval is
   never inferred from actor kind, tool, capability, prior event, or external data.
4. Any mismatched trace/result identity or unknown finding event fails closed.
5. Violation paths are observed root-to-terminal shortest paths with deterministic tie breaking.
6. Strict formatting, linting, typing, deterministic offline tests, at least 95% branch coverage,
   source/wheel construction, metadata validation, and immutable-pinned CI pass.
