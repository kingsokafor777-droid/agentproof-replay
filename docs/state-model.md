# Replay State and Path Model

## Snapshot state

Each snapshot describes the trace immediately after one observed event. Aggregate lists retain first
observation order and are deduplicated. Event outcome buckets are mutually exclusive. Approval
evidence contains only approval IDs attached to events whose state is exactly `approved`.

| State field | Source |
|---|---|
| `observed_event_ids` | Core event order |
| Outcome buckets | `ToolCall.outcome` |
| `observed_tool_ids` | `ToolCall.tool.tool_id` |
| Capabilities and labels | Typed Core tuples only |
| `approved_evidence_ids` | Event-local `Approval.state == approved` and Core approval ID |

## Path selection

The graph root is the first event. Every subsequent event has a sequence edge; therefore all nodes
are observable from the root. Parent edges expose Core lineage and are traversed before sequence
edges when candidates have equal hop count. Breadth-first search selects the fewest edges.

Finding paths terminate at the highest-sequence finding event. If a finding mentions multiple
events, the output does not assert that the other events were not relevant; it records a stable
terminal point for a reproducible shortest observed route.
