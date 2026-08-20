"""Local-only CLI for deterministic AgentProof workflow replay."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path
from typing import cast

from agentproof_core import PolicyResult, WorkflowTrace

from agentproof_replay.replay import ReplayInputError, replay_trace, replay_with_policy_result


def _timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _replay(args: argparse.Namespace) -> int:
    try:
        trace = WorkflowTrace.model_validate(
            json.loads(Path(args.trace).read_text(encoding="utf-8"))
        )
        replayed_at = _timestamp(args.replayed_at)
        if args.policy_result is None:
            report = replay_trace(trace, replayed_at)
        else:
            result_data = json.loads(Path(args.policy_result).read_text(encoding="utf-8"))
            result = PolicyResult.model_validate(result_data)
            report = replay_with_policy_result(trace, result, replayed_at)
    except (OSError, ValueError, ReplayInputError) as error:
        print(f"INVALID: {error}", file=sys.stderr)
        return 2
    print(json.dumps(report.to_dict(), indent=2, sort_keys=True))
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the local-only replay CLI without network or tool operations."""

    parser = argparse.ArgumentParser(prog="agentproof-replay")
    parser.add_argument("trace", help="Path to a Core WorkflowTrace JSON document.")
    parser.add_argument("--policy-result", help="Optional Core PolicyResult JSON document.")
    parser.add_argument("--replayed-at", required=True, help="Explicit ISO-8601 replay timestamp.")
    parser.set_defaults(handler=_replay)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run replay and return a process-style status code."""

    args = build_parser().parse_args(argv)
    handler = cast(Callable[[argparse.Namespace], int], args.handler)
    return handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
