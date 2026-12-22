import argparse
import json
import os
import time
from datetime import datetime
from pathlib import Path

import yaml
from langgraph.errors import GraphRecursionError

from evals.checks import differences, expected_state, snapshot
from evals.simulated_customer import CUSTOMER_MODEL, DONE, customer_reply
from evals.systems import AgentSystem, NoopSystem
from evals.workflow import WorkflowSystem
from support_agent.seed import seed

from evals.workflow_v2 import WorkflowV2System

from langchain_core.tracers.langchain import wait_for_all_tracers
from langsmith import tracing_context

import sys                                  


SCENARIOS = Path(__file__).parent / "scenarios.yaml"
RESULTS = Path(__file__).parent / "results"
MAX_TURNS = 8
SYSTEMS = {"agent": AgentSystem, "workflow": WorkflowSystem, "workflow_v2": WorkflowV2System, "noop": NoopSystem}

# USD per 1M tokens: (input, output). Cached input is cheaper, so these are upper bounds.
PRICES = {"gpt-6-luna": (0.10, 0.50), "gpt-6.1-terra": (1.00, 5.00)}


def cost(model: str, input_tokens: int, output_tokens: int) -> float:
    price_in, price_out = PRICES.get(model, (0.0, 0.0))
    return (input_tokens * price_in + output_tokens * price_out) / 1_000_000


def run_scenario(scenario: dict, system_name: str, trace: bool = False) -> dict:

    seed()
    baseline = snapshot()
    system = SYSTEMS[system_name](approve=scenario.get("approve", True))

    metadata = {
        "thread_id": getattr(system, "thread_id", "none"),
        "system": system_name,
        "scenario": scenario["id"],
    }

    transcript = [("customer", scenario["opening"])]
    approvals, error = 0, None
    customer_in = customer_out = 0
    start = time.perf_counter()
    try:
        for _ in range(MAX_TURNS):
            with tracing_context(enabled=trace, metadata=metadata, tags=[system_name]):
                agent_text, n = system.turn(transcript[-1][1])
            approvals += n
            transcript.append(("agent", agent_text))
            customer_text, usage = customer_reply(scenario["persona"], transcript)
            customer_in += usage.get("input_tokens", 0)
            customer_out += usage.get("output_tokens", 0)
            if DONE in customer_text:
                break
            transcript.append(("customer", customer_text))
        else:
            error = f"not finished after {MAX_TURNS} turns"
    except GraphRecursionError:
        error = "step limit reached"
    seconds = time.perf_counter() - start

    diffs = differences(snapshot(), expected_state(baseline, scenario.get("expect", {})))
    reasons = ([error] if error else []) + diffs
    expected = scenario.get("approval_expected", False)
    if (approvals > 0) != expected:
        reasons.append(f"approval expected={expected}, requested={approvals > 0}")

    stats = system.stats()
    return {
        "id": scenario["id"],
        "category": scenario["category"],
        "system": system_name,
        "reasoning_effort": os.getenv("LLM_REASONING_EFFORT", "low"),
        "success": not reasons,
        "reasons": reasons,
        "seconds": round(seconds, 1),
        "turns": sum(1 for role, _ in transcript if role == "customer"),
        **stats,
        "agent_cost_usd": cost(os.environ["LLM_MODEL"], stats["input_tokens"], stats["output_tokens"]),
        "customer_cost_usd": cost(CUSTOMER_MODEL, customer_in, customer_out),
        "transcript": transcript,
    }


def summarize(results: list[dict]) -> None:
    n = len(results)
    passed = sum(r["success"] for r in results)
    print(f"\nPassed {passed}/{n} ({passed / n:.0%})")

    by_category: dict[str, list[bool]] = {}
    for r in results:
        by_category.setdefault(r["category"], []).append(r["success"])
    for category, outcomes in by_category.items():
        print(f"  {category:<10} {sum(outcomes)}/{len(outcomes)}")

    def avg(key: str) -> float:
        return sum(r[key] for r in results) / n

    print(
        f"Per conversation: {avg('model_calls'):.1f} model calls, {avg('tool_calls'):.1f} tool calls, "
        f"{avg('seconds'):.1f}s, agent ${avg('agent_cost_usd'):.4f} (customer ${avg('customer_cost_usd'):.4f})"
    )

    by_id: dict[str, list[bool]] = {}
    for r in results:
        by_id.setdefault(r["id"], []).append(r["success"])
    flaky = [i for i, outcomes in by_id.items() if 0 < sum(outcomes) < len(outcomes)]
    if flaky:
        print(f"Flaky (passed only sometimes): {', '.join(flaky)}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--system", choices=SYSTEMS, default="agent")
    parser.add_argument("--trace", action="store_true", help="send traces to LangSmith")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--only", help="run a single scenario by id")
    parser.add_argument("--category", help="run one category, e.g. messy")
    parser.add_argument("--verbose", action="store_true", help="print each conversation")
    parser.add_argument("--min-pass", type=float, default=0.0, help="fail below this pass rate, e.g. 0.9")
    args = parser.parse_args()

    scenarios = yaml.safe_load(SCENARIOS.read_text(encoding="utf-8"))
    if args.only:
        scenarios = [s for s in scenarios if s["id"] == args.only]
    if args.category:
        scenarios = [s for s in scenarios if s["category"] == args.category]

    results = []
    for run in range(1, args.runs + 1):
        for scenario in scenarios:
            r = run_scenario(scenario, args.system, args.trace)
            r["run"] = run
            results.append(r)
            mark = "PASS" if r["success"] else "FAIL"
            print(
                f"run {run}  {mark}  {r['id']:<30} {r['seconds']:>5.1f}s  {r['model_calls']:>2} calls  "
                f"${r['agent_cost_usd']:.4f}  {'; '.join(r['reasons'])}"
            )
            if args.verbose:
                for role, text in r["transcript"]:
                    print(f"      {role:>8}: {text}")

    summarize(results)

    RESULTS.mkdir(exist_ok=True)
    effort = os.getenv("LLM_REASONING_EFFORT", "low")
    model = f"{os.environ['LLM_MODEL']}-{effort}" if args.system != "noop" else "none"
    path = RESULTS / f"{datetime.now():%Y%m%d-%H%M%S}_{args.system}_{model}.json"
    path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {path}")
    wait_for_all_tracers()
    if sum(r["success"] for r in results) / len(results) < args.min_pass:
        sys.exit(1)


if __name__ == "__main__":
    main()