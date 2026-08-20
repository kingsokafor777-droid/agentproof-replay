# Threat Model

| Threat | Control |
|---|---|
| A trace is mistaken for live execution | Documentation and API define replay as evidence reconstruction only; no transport or tool runtime exists. |
| Policy finding is correlated to wrong trace | Trace ID and canonical fingerprint must match; unknown finding events fail closed. |
| Approval is inferred from context | Only `Approval.state == approved` on the same event contributes approval evidence. |
| Secret/result leakage | Reports omit arbitrary attributes, arguments, results, headers, prompts, credentials, and metadata. |
| Non-deterministic path evidence | Ordered graph construction, stable parent-first BFS tie-break, and no external state. |
| Resource exhaustion | Event/finding limits, bounded in-memory graph, and no recursive or external resolution. |

The package cannot prove trace integrity, policy correctness, authorization, consent, or actual
side-effect completion beyond the event’s recorded Core outcome.
