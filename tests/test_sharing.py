"""Checks that facts and conversation survive agent handoffs."""
from types import SimpleNamespace

import agent
from state import CustomerState


def fake_context(state):
    return SimpleNamespace(userdata=state)


def test_state_update_and_summary():
    s = CustomerState()
    assert s.update(name="Asha", budget="200 a month", note="wants annual billing") == ["name", "budget", "note"]
    assert s.update(name="Asha") == []  # no change
    text = s.summary()
    assert "name: Asha" in text and "budget: 200 a month" in text and "annual billing" in text


def test_save_tool_logic_ignores_empty_values():
    s = CustomerState()
    assert agent._save_customer_info(s, name="", company="Acme") == "Saved."
    assert s.name == "" and s.company == "Acme"


def test_handoff_carries_facts_into_next_agents_instructions():
    state = CustomerState()
    state.update(name="Asha", team_size="12 people", product_interest="Premium Software Suite")
    sales = agent.SalesAgent(customer=state)

    new_agent = agent.hand_off(fake_context(state), sales, agent.PricingAgent, "pricing")

    assert isinstance(new_agent, agent.PricingAgent)
    assert new_agent.customer is state                      # the same shared object
    assert "name: Asha" in new_agent.instructions
    assert "team size: 12 people" in new_agent.instructions
    assert "already spoke with: pricing" in new_agent.instructions


def test_facts_saved_by_one_agent_reach_the_next_two_hops():
    state = CustomerState()
    sales = agent.SalesAgent(customer=state)
    agent._save_customer_info(state, name="Ravi")
    tech = agent.hand_off(fake_context(state), sales, agent.TechnicalAgent, "technical")
    agent._save_customer_info(state, needs="single sign-on")
    pricing = agent.hand_off(fake_context(state), tech, agent.PricingAgent, "pricing")
    agent._save_customer_info(state, note="asked for a discount")
    escalation = agent.hand_off(fake_context(state), pricing, agent.EscalationAgent, "escalation")
    assert "name: Ravi" in pricing.instructions and "needs: single sign-on" in pricing.instructions
    assert "name: Ravi" in escalation.instructions and "asked for a discount" in escalation.instructions


def test_every_agent_has_the_save_and_product_tools():
    for cls in (agent.SalesAgent, agent.TechnicalAgent, agent.PricingAgent, agent.EscalationAgent):
        names = {t.id for t in cls().tools}
        assert {"save_customer_info", "list_products", "get_pricing"} <= names


def test_all_four_agents_can_reach_each_other():
    assert {"switch_to_tech_support", "switch_to_pricing", "switch_to_escalation"} <= {t.id for t in agent.SalesAgent().tools}
    assert {"switch_to_sales", "switch_to_pricing", "switch_to_escalation"} <= {t.id for t in agent.TechnicalAgent().tools}
    assert {"switch_to_sales", "switch_to_tech_support", "switch_to_escalation"} <= {t.id for t in agent.PricingAgent().tools}
    assert {"switch_to_sales", "switch_to_tech_support", "switch_to_pricing"} <= {t.id for t in agent.EscalationAgent().tools}


def test_prompt_lists_products_but_not_prices():
    instructions = agent.SalesAgent().instructions
    assert "Premium Software Suite" in instructions and "plans: Basic, Pro, Enterprise" in instructions
    assert "199" not in instructions


def test_pricing_agent_prompt_includes_exact_prices():
    instructions = agent.PricingAgent().instructions
    assert "99 dollars per month" in instructions
    assert "199 dollars per month" in instructions
    assert "299 dollars per month" in instructions
