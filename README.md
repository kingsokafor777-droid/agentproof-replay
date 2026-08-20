# AgentProof Replay

> **Deterministic replay evidence for AgentProof workflow traces.**

AgentProof Replay reconstructs the typed observable state of an immutable `agentproof-core`
workflow trace. It produces state snapshots, a compact sequence graph, approval observations, and
shortest observed paths to supplied policy findings—without re-running an agent, invoking a tool,
or contacting a service.

## What replay means here

Replay is evidence reconstruction, not simulation. For every Core event, the package reports only
typed facts already present in the contract: event ID, outcome, side effect, approval state, tool
identifier, requested capabilities, and data labels. It does not copy arbitrary event attributes,
prompts, arguments, results, headers, credentials, or external metadata.

```bash
python -m pip install -e "../agentproof-core"
python -m pip install -e ".[dev]"

agentproof-replay fixtures/approval-path.trace.json \
  --replayed-at 2026-08-20T12:30:00Z
```

Pass `--policy-result <path>` to add shortest trace-backed paths for Core findings. The optional
result must carry the same trace ID and canonical fingerprint; unknown finding events fail closed.

## Graph and approval semantics

| Concept | Deterministic behavior |
|---|---|
| Graph nodes | One node for each observed event. |
| Graph edges | A chronological sequence edge between adjacent events and a parent edge for every declared Core parent relation. |
| Shortest path | Breadth-first observed root-to-terminal path; parent edges break equal-length ties ahead of sequence edges. |
| Approval | Only the current event’s Core `approved` state contributes approval evidence. Replay never inherits or infers an approval. |
| Irreversible action | A non-approved irreversible event gets a diagnostic, not a synthetic finding or rewritten trace. |

Read the full [architecture](docs/architecture.md), [state model](docs/state-model.md),
[compatibility policy](docs/compatibility.md), and [threat model](docs/threat-model.md) before CI
integration.

## Explicit non-features

No live replay, network transport, policy evaluation, graph database, model invocation, tool call,
approval grant, approval session inference, background worker, dynamic expression, or external
state is supported in v0.1.

## Development

```bash
ruff check .
ruff format --check .
mypy
pytest
python -m build
twine check dist/*
```

All tests are local, deterministic, and use sealed synthetic Core traces and policy results.

## License

Licensed under the [Apache License 2.0](LICENSE).
