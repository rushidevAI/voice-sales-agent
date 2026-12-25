"""Checks the agents are wired correctly without calling any AI service."""
import agent


def tool_names(a):
    return {t.id for t in a.tools}


def test_all_agents_have_product_tools():
    for cls in (agent.SalesAgent, agent.TechnicalAgent, agent.PricingAgent, agent.EscalationAgent):
        names = tool_names(cls())
        assert {"list_products", "get_pricing"} <= names


def test_handoff_tools_exist():
    assert {"switch_to_tech_support", "switch_to_pricing", "switch_to_escalation"} <= tool_names(agent.SalesAgent())
    assert {"switch_to_sales", "switch_to_pricing", "switch_to_escalation"} <= tool_names(agent.TechnicalAgent())
    assert {"switch_to_sales", "switch_to_tech_support", "switch_to_escalation"} <= tool_names(agent.PricingAgent())
    assert {"switch_to_sales", "switch_to_tech_support", "switch_to_pricing"} <= tool_names(agent.EscalationAgent())


def test_instructions_contain_grounding_rules():
    instructions = agent.SalesAgent().instructions
    assert "I don't have that information" in instructions
    assert "Never invent prices" in instructions


def test_turn_handling_uses_config(monkeypatch):
    monkeypatch.setattr(agent.config, "ENDPOINTING_MIN_DELAY", 0.35)
    monkeypatch.setattr(agent.config, "PREEMPTIVE_TTS", True)
    opts = agent.build_turn_handling()
    assert opts["endpointing"]["min_delay"] == 0.35
    assert opts["preemptive_generation"]["enabled"] is True
    assert opts["preemptive_generation"]["preemptive_tts"] is True
