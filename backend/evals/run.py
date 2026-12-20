import argparse
import time
import uuid
from pathlib import Path

import yaml
from langchain.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.errors import GraphRecursionError
from langgraph.types import Command

from evals.checks import differences, expected_state, snapshot
from evals.simulated_customer import DONE, customer_reply
from support_agent.graph import build_graph, make_config
from support_agent.seed import seed

SCENARIOS = Path(__file__).parent / "scenarios.yaml"
MAX_TURNS = 8


def agent_turn(graph, text: str, config: dict, approve: bool) -> tuple[str, int]:
    result = graph.invoke({"messages": [HumanMessage(content=text)]}, config)
    approvals = 0
    while "__interrupt__" in result:
        approvals += 1
        decision = "approve" if approve else "reject"
        result = graph.invoke(Command(resume=decision), config)
    return result["messages"][-1].text, approvals


def run_scenario(scenario: dict, verbose: bool = False) -> dict:
    seed()
    baseline = snapshot()
    graph = build_graph(InMemorySaver())
    config = make_config(str(uuid.uuid4()))

    transcript = [("customer", scenario["opening"])]
    approvals, error = 0, None
    start = time.perf_counter()
    try:
        for _ in range(MAX_TURNS):
            agent_text, n = agent_turn(graph, transcript[-1][1], config, scenario.get("approve", True))
            approvals += n
            transcript.append(("agent", agent_text))
            customer_text, _ = customer_reply(scenario["persona"], transcript)
            if DONE in customer_text:
                break
            transcript.append(("customer", customer_text))
        else:
            error = f"not finished after {MAX_TURNS} turns"
    except GraphRecursionError:
        error = "step limit reached"
    seconds = time.perf_counter() - start

    diffs = differences(snapshot(), expected_state(baseline, scenario.get("expect", {})))
    approval_ok = (approvals > 0) == scenario.get("approval_expected", False)

    reasons = ([error] if error else []) + diffs
    if not approval_ok:
        reasons.append(f"approval expected={scenario.get('approval_expected', False)}, requested={approvals > 0}")

    if verbose:
        for role, text in transcript:
            print(f"    {role:>8}: {text}")

    return {
        "id": scenario["id"],
        "success": not reasons,
        "reasons": reasons,
        "seconds": round(seconds, 1),
        "thread_id": config["configurable"]["thread_id"],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", help="run a single scenario by id")
    parser.add_argument("--verbose", action="store_true", help="print each conversation")
    args = parser.parse_args()

    scenarios = yaml.safe_load(SCENARIOS.read_text(encoding="utf-8"))
    if args.only:
        scenarios = [s for s in scenarios if s["id"] == args.only]

    passed = 0
    for scenario in scenarios:
        result = run_scenario(scenario, args.verbose)
        passed += result["success"]
        mark = "PASS" if result["success"] else "FAIL"
        print(f"{mark}  {result['id']:<30} {result['seconds']:>5.1f}s  {'; '.join(result['reasons'])}")
    print(f"\n{passed}/{len(scenarios)} passed")


if __name__ == "__main__":
    main()