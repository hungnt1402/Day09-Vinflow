"""
Tests for Policy Agent (LLM wrapper + cross-check).
Uses fake LLM client — no API key needed.
Owner: Nguyễn Xuân Quân (M4) — Package T30
"""
import pytest
import asyncio
from decimal import Decimal

from vinflow.agents.policy_agent import (
    PolicyAgent, PolicyAgentResult, _compute_diff, _build_payload,
)
from vinflow.policy.ec_policy_v2 import (
    OrderInfo, OrderProductInfo, PaymentInfo, DeliveryInfo, CustomerInfo,
    evaluate as canonical_evaluate,
)


# --- Fake LLM ---

class FakeLLMCorrect:
    """Returns whatever the canonical engine would return."""
    def __init__(self, canonical_result):
        self._canonical = canonical_result

    async def parse(self, agent_name, system_prompt, payload, response_model):
        return {
            "primary_issue": self._canonical.primary_issue,
            "secondary_issues": self._canonical.secondary_issues,
            "case_status": self._canonical.case_status,
            "resolution_actions": self._canonical.resolution_actions,
        }


class FakeLLMWrong:
    """Always returns wrong primary_issue."""
    async def parse(self, agent_name, system_prompt, payload, response_model):
        return {
            "primary_issue": "unsupported_late_claim",
            "secondary_issues": [],
            "case_status": "no_action",
            "resolution_actions": ["reject_late_refund"],
        }


class FakeLLMError:
    """Always raises an exception."""
    async def parse(self, agent_name, system_prompt, payload, response_model):
        raise ConnectionError("Fake API error")


# --- Fixtures ---

def _canceled_case():
    order = OrderInfo(order_id="ORD1", order_status="canceled")
    op = OrderProductInfo(item_count=2, unique_seller_count=1, unique_category_count=1,
                          item_ids=["ORD1:1", "ORD1:2"], seller_ids=["S1"],
                          product_ids=["P1"], category_names=["cat1"])
    pay = PaymentInfo(payment_total_brl=Decimal("100.00"), item_total_brl=Decimal("85.00"),
                      freight_total_brl=Decimal("15.00"), expected_total_brl=Decimal("100.00"),
                      difference_brl=Decimal("0.00"), reconciled=True, payment_count=1)
    dlv = DeliveryInfo(delivered_at=None, estimated_delivery_at=None, carrier_handoff_at=None,
                       delivery_variance_hours=None)
    cust = CustomerInfo(customer_unique_id="CU1")
    return order, op, pay, dlv, cust


# --- Tests ---

class TestPolicyAgent:
    def test_llm_matches_canonical(self):
        order, op, pay, dlv, cust = _canceled_case()
        canonical = canonical_evaluate(order, op, pay, dlv, cust)
        llm = FakeLLMCorrect(canonical)
        agent = PolicyAgent()

        result = asyncio.run(agent.decide(
            "EC_001", "ORD1", order, op, pay, dlv, cust, llm,
        ))
        assert result.source == "match"
        assert result.llm_attempts == 1
        assert result.decision.primary_issue == "canceled_order_paid"

    def test_llm_wrong_canonical_override(self):
        order, op, pay, dlv, cust = _canceled_case()
        llm = FakeLLMWrong()
        agent = PolicyAgent()

        result = asyncio.run(agent.decide(
            "EC_001", "ORD1", order, op, pay, dlv, cust, llm,
        ))
        assert result.source == "canonical_override"
        assert result.llm_attempts == 2
        # Canonical always wins
        assert result.decision.primary_issue == "canceled_order_paid"
        assert len(result.diffs) > 0

    def test_llm_error_fallback(self):
        order, op, pay, dlv, cust = _canceled_case()
        llm = FakeLLMError()
        agent = PolicyAgent()

        result = asyncio.run(agent.decide(
            "EC_001", "ORD1", order, op, pay, dlv, cust, llm,
        ))
        assert result.source == "canonical_override"
        assert result.decision.primary_issue == "canceled_order_paid"

    def test_canonical_always_correct_refund(self):
        order, op, pay, dlv, cust = _canceled_case()
        llm = FakeLLMWrong()
        agent = PolicyAgent()

        result = asyncio.run(agent.decide(
            "EC_001", "ORD1", order, op, pay, dlv, cust, llm,
        ))
        assert result.decision.recommended_refund_brl == Decimal("100.00")
        assert result.decision.case_status == "action_required"


class TestComputeDiff:
    def test_no_diff(self):
        canonical = canonical_evaluate(*_canceled_case())
        llm_result = {
            "primary_issue": canonical.primary_issue,
            "secondary_issues": canonical.secondary_issues,
            "case_status": canonical.case_status,
            "resolution_actions": canonical.resolution_actions,
        }
        assert _compute_diff(canonical, llm_result) == []

    def test_primary_diff(self):
        canonical = canonical_evaluate(*_canceled_case())
        llm_result = {"primary_issue": "unsupported_late_claim",
                      "secondary_issues": [], "case_status": "no_action",
                      "resolution_actions": []}
        diffs = _compute_diff(canonical, llm_result)
        assert any("primary_issue" in d for d in diffs)


class TestBuildPayload:
    def test_payload_structure(self):
        order, op, pay, dlv, cust = _canceled_case()
        payload = _build_payload("EC_001", "ORD1", order, op, pay, dlv, cust)
        assert payload["case_id"] == "EC_001"
        assert payload["order"]["order_status"] == "canceled"
        assert payload["payment"]["payment_count"] == 1
