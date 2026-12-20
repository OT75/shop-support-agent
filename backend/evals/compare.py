import json
from pathlib import Path

RESULTS = Path(__file__).parent / "results"

print(f"{'file':<48} {'pass':>7} {'calls':>6} {'in tok':>8} {'out tok':>8} {'sec':>6} {'cost $':>8}")
for path in sorted(RESULTS.glob("*.json")):
    rows = json.loads(path.read_text(encoding="utf-8"))
    n = len(rows)

    def avg(key: str) -> float:
        return sum(r[key] for r in rows) / n

    passed = sum(r["success"] for r in rows)
    print(
        f"{path.name:<48} {passed:>3}/{n:<3} {avg('model_calls'):>6.1f} {avg('input_tokens'):>8.0f} "
        f"{avg('output_tokens'):>8.0f} {avg('seconds'):>6.1f} {avg('agent_cost_usd'):>8.5f}"
    )