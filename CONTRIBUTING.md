# Contributing to AgentProof Replay

Contributions must retain the offline evidence-reconstruction boundary. Do not add a network
transport, live agent/tool execution, policy engine, graph database, background worker, approval
inference, external state, dynamic expression evaluation, or source-data mutation.

Any change to snapshot semantics, graph edge ordering, path selection, approval interpretation,
finding correlation, or report identity requires a sealed fixture, deterministic contract test,
documentation update, and compatibility classification.
