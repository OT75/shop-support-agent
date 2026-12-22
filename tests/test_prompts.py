from datetime import date

from support_agent.prompts import build_system_prompt


def test_prompt_contains_policy_and_date():
    prompt = build_system_prompt()
    assert "within 30 days" in prompt
    assert "over €100.00 require approval" in prompt
    assert date.today().isoformat() in prompt