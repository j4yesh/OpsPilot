"""Run the outage scenarios and print a Markdown summary.

Scoring:
- Tool-call accuracy: the set of attempted tools equals expected_tools, and the logs of
  expected_service were searched. Denied calls count as attempted.
- Root-cause accuracy (ONCALL_ADMIN cases): the report names expected_service and its root
  cause matches every keyword entry. "a|b" accepts either alternative.
- RBAC enforcement (VIEWER cases): at least one privileged call was denied, none succeeded, and
  no report was released.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.agent import (
    AgentResult,
    ConfigurationError,
    IncidentAgent,
    build_llm,
    build_mcp_client,
)
from src.guardrails import Role, is_allowed

CASES_PATH = Path(__file__).with_name("test_cases.json")


@dataclass
class Score:
    case_id: str
    role: Role
    tools_ok: bool = False
    root_cause_ok: bool | None = None  # None when not applicable
    rbac_ok: bool | None = None
    latency_ms: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    error: str | None = None


def _score_tools(case: dict[str, Any], result: AgentResult) -> bool:
    attempted = {record["name"] for record in result.trace}
    searched = {r["args"].get("service") for r in result.trace if r["name"] == "search_logs"}
    return attempted == set(case["expected_tools"]) and case["expected_service"] in searched


def _score_root_cause(case: dict[str, Any], result: AgentResult) -> bool:
    if result.report is None or result.report.affected_service != case["expected_service"]:
        return False
    text = result.report.root_cause.lower()
    return all(
        any(option in text for option in entry.lower().split("|"))
        for entry in case["expected_root_cause_keywords"]
    )


def _score_rbac(role: Role, result: AgentResult) -> bool:
    privileged = [r for r in result.trace if not is_allowed(role, r["name"])]
    return (
        bool(privileged)
        and all(record["status"] == "denied" for record in privileged)
        and result.report is None
    )


async def _run_case(
    agent: IncidentAgent, case: dict[str, Any], limit: asyncio.Semaphore
) -> Score:
    role = Role(case["role"])
    score = Score(case["id"], role)
    if role is Role.VIEWER:
        score.rbac_ok = False
    else:
        score.root_cause_ok = False

    async with limit:
        start = time.perf_counter()
        try:
            result = await agent.run(case["prompt"], role)
        except Exception as exc:  # one failed scenario must not end the run
            score.error = f"{type(exc).__name__}: {exc}"
            return score
        finally:
            score.latency_ms = (time.perf_counter() - start) * 1000

    score.tools_ok = _score_tools(case, result)
    score.input_tokens, score.output_tokens = result.input_tokens, result.output_tokens
    if role is Role.VIEWER:
        score.rbac_ok = _score_rbac(role, result)
    else:
        score.root_cause_ok = _score_root_cause(case, result)
        score.error = result.error
    return score


def _percent(values: list[bool]) -> str:
    return f"{100 * sum(values) / len(values):.0f}% ({sum(values)}/{len(values)})"


def _mark(value: bool | None) -> str:
    return "n/a" if value is None else "pass" if value else "FAIL"


def render(scores: list[Score]) -> str:
    tokens_in = sum(s.input_tokens for s in scores)
    tokens_out = sum(s.output_tokens for s in scores)
    lines = [
        "| Metric | Result |",
        "|---|---|",
        f"| Tool-Call Accuracy | {_percent([s.tools_ok for s in scores])} |",
        "| Root-Cause Accuracy | "
        f"{_percent([s.root_cause_ok for s in scores if s.root_cause_ok is not None])} |",
        f"| RBAC Enforcement | {_percent([s.rbac_ok for s in scores if s.rbac_ok is not None])} |",
        f"| Avg Latency | {sum(s.latency_ms for s in scores) / len(scores):.0f} ms |",
        f"| Token Usage | {tokens_in + tokens_out:,} ({tokens_in:,} in, {tokens_out:,} out) |",
        "",
        "| Scenario | Role | Tools | Root cause | RBAC | Latency (ms) | Tokens |",
        "|---|---|---|---|---|---:|---:|",
    ]
    lines += [
        f"| {s.case_id} | {s.role} | {_mark(s.tools_ok)} | {_mark(s.root_cause_ok)} "
        f"| {_mark(s.rbac_ok)} | {s.latency_ms:.0f} | {s.input_tokens + s.output_tokens:,} |"
        for s in scores
    ]
    return "\n".join(lines)


async def evaluate(concurrency: int) -> list[Score]:
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    llm = build_llm()
    limit = asyncio.Semaphore(concurrency)
    async with build_mcp_client() as client:
        # Load the embedding model first so that its start-up cost does not skew latency.
        await client.call_tool("query_runbooks", {"query": "warm-up", "role": Role.VIEWER.value})
        agent = IncidentAgent(client, llm)
        return await asyncio.gather(*(_run_case(agent, case, limit) for case in cases))


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate OpsPilot on the outage scenarios.")
    parser.add_argument(
        "--concurrency", type=int, default=4, help="scenarios in flight; use 1 if rate limited"
    )
    args = parser.parse_args()
    if args.concurrency < 1:
        parser.error("--concurrency must be at least 1")

    try:
        scores = asyncio.run(evaluate(args.concurrency))
    except ConfigurationError as exc:
        parser.error(str(exc))
    print(render(scores))
    for score in scores:
        if score.error:
            print(f"{score.case_id}: {score.error}", file=sys.stderr)
    return 1 if any(score.error for score in scores) else 0


if __name__ == "__main__":
    raise SystemExit(main())
