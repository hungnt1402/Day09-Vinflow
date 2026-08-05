"""
Tests for EC_POLICY_V2 deterministic policy engine.
Owner: Nguyễn Xuân Quân (M4) — Package T30
"""
import pytest
from decimal import Decimal

from vinflow.policy.ec_policy_v2 import (
    OrderInfo, OrderProductInfo, PaymentInfo, DeliveryInfo, CustomerInfo,
    SellerHandoffInfo, PrimaryIssue, determine_primary_issue,
    determine_secondary_issues, determine_responsible_parties,
    calculate_refund, determine_case_status, determine_resolution_actions,
    build_evidence_ids, build_root_cause_analysis, evaluate,
)


# --- Fixtures ---

def _order(status="delivered", order_id="ORD_001"):
    return OrderInfo(order_id=order_id, order_status=status)


def _payment(total=Decimal("100.00"), freight=Decimal("15.00"), item=Decimal("85.00"),
             count=1, reconciled=True, expected=None, diff=None):
    exp = expected if expected is not None else (item + freight if item is not None else None)
    d = diff if diff is not None else (total - exp if exp is not None else None)
    return PaymentInfo(
        payment_total_brl=total, item_total_brl=item, freight_total_brl=freight,
        expected_total_brl=exp, difference_brl=d, reconciled=reconciled,
        payment_count=count, payment_types=["credit_card"],
    )


def _delivery(variance=Decimal("10.00"), late_sellers=None):
    return DeliveryInfo(
        delivered_at="2018-03-31 15:00:00", estimated_delivery_at="2018-03-28 00:00:00",
        carrier_handoff_at="2018-03-15 10:00:00", delivery_variance_hours=variance,
        seller_handoff_analysis=[], late_handoff_seller_ids=late_sellers or [],
    )


def _order_product(items=1, sellers=1, categories=1):
    return OrderProductInfo(
        item_count=items, unique_seller_count=sellers, unique_category_count=categories,
        item_ids=[f"ORD_001:{i}" for i in range(1, items + 1)],
        seller_ids=[f"S{i}" for i in range(1, sellers + 1)],
        product_ids=[f"P{i}" for i in range(1, items + 1)],
        category_names=[f"cat{i}" for i in range(1, categories + 1)],
    )


def _customer(related=None):
    return CustomerInfo(customer_unique_id="CU_001", related_order_ids=related or [])


# === PRIMARY ISSUE TESTS (Priority Order) ===

class TestPrimaryIssuePriority:
    def test_canceled_order_paid(self):
        result = determine_primary_issue(
            _order("canceled"), _payment(total=Decimal("50.00")),
            _delivery(variance=Decimal("10.00"), late_sellers=["S1"]),
        )
        assert result == PrimaryIssue.CANCELED_ORDER_PAID

    def test_unavailable_order_paid(self):
        result = determine_primary_issue(
            _order("unavailable"), _payment(total=Decimal("50.00")),
            _delivery(variance=Decimal("10.00")),
        )
        assert result == PrimaryIssue.UNAVAILABLE_ORDER_PAID

    def test_canceled_beats_unavailable(self):
        """canceled has higher priority than unavailable."""
        result = determine_primary_issue(
            _order("canceled"), _payment(), _delivery(),
        )
        assert result == PrimaryIssue.CANCELED_ORDER_PAID

    def test_late_delivery_seller(self):
        result = determine_primary_issue(
            _order("delivered"), _payment(),
            _delivery(variance=Decimal("10.00"), late_sellers=["S1"]),
        )
        assert result == PrimaryIssue.LATE_DELIVERY_SELLER

    def test_late_delivery_logistics(self):
        result = determine_primary_issue(
            _order("delivered"), _payment(),
            _delivery(variance=Decimal("10.00"), late_sellers=[]),
        )
        assert result == PrimaryIssue.LATE_DELIVERY_LOGISTICS

    def test_valid_split_payment(self):
        result = determine_primary_issue(
            _order("delivered"),
            _payment(count=2, reconciled=True),
            _delivery(variance=Decimal("-5.00")),
        )
        assert result == PrimaryIssue.VALID_SPLIT_PAYMENT

    def test_unsupported_late_claim(self):
        result = determine_primary_issue(
            _order("delivered"),
            _payment(count=1, reconciled=True),
            _delivery(variance=Decimal("-5.00")),
        )
        assert result == PrimaryIssue.UNSUPPORTED_LATE_CLAIM

    def test_canceled_beats_late_seller(self):
        """canceled_order_paid has priority over late_delivery_seller."""
        result = determine_primary_issue(
            _order("canceled"), _payment(),
            _delivery(variance=Decimal("10.00"), late_sellers=["S1"]),
        )
        assert result == PrimaryIssue.CANCELED_ORDER_PAID

    def test_late_seller_beats_split_payment(self):
        """late_delivery_seller has priority over valid_split_payment."""
        result = determine_primary_issue(
            _order("delivered"), _payment(count=2, reconciled=True),
            _delivery(variance=Decimal("10.00"), late_sellers=["S1"]),
        )
        assert result == PrimaryIssue.LATE_DELIVERY_SELLER


# === SECONDARY ISSUES TESTS ===

class TestSecondaryIssues:
    def test_all_five(self):
        issues = determine_secondary_issues(
            _order_product(items=3, sellers=2, categories=2),
            _payment(count=2), _customer(related=["O2"]),
        )
        assert issues == [
            "multi_item_order", "multi_seller_order", "split_payment",
            "repeat_customer", "multiple_categories",
        ]

    def test_none(self):
        issues = determine_secondary_issues(
            _order_product(items=1, sellers=1, categories=1),
            _payment(count=1), _customer(related=[]),
        )
        assert issues == []

    def test_order_preserved(self):
        """multi_item before split_payment even if split detected first."""
        issues = determine_secondary_issues(
            _order_product(items=2, sellers=1, categories=1),
            _payment(count=3), _customer(),
        )
        assert issues == ["multi_item_order", "split_payment"]


# === REFUND TESTS ===

class TestRefund:
    def test_canceled_full_refund(self):
        r = calculate_refund(PrimaryIssue.CANCELED_ORDER_PAID, _payment(total=Decimal("212.27")))
        assert r == Decimal("212.27")

    def test_late_freight_refund(self):
        r = calculate_refund(PrimaryIssue.LATE_DELIVERY_SELLER, _payment(freight=Decimal("18.27")))
        assert r == Decimal("18.27")

    def test_no_refund_split(self):
        r = calculate_refund(PrimaryIssue.VALID_SPLIT_PAYMENT, _payment())
        assert r == Decimal("0.00")

    def test_no_refund_unsupported(self):
        r = calculate_refund(PrimaryIssue.UNSUPPORTED_LATE_CLAIM, _payment())
        assert r == Decimal("0.00")


# === CASE STATUS TESTS ===

class TestCaseStatus:
    def test_action_required(self):
        assert determine_case_status(Decimal("10.00")) == "action_required"

    def test_no_action(self):
        assert determine_case_status(Decimal("0.00")) == "no_action"


# === ACTIONS TESTS ===

class TestActions:
    def test_canceled_with_multi_seller_split(self):
        actions = determine_resolution_actions(
            PrimaryIssue.CANCELED_ORDER_PAID,
            ["multi_seller_order", "split_payment"], "action_required",
        )
        assert actions == [
            "issue_full_refund", "verify_refund_completion",
            "coordinate_multi_seller_case", "verify_payment_allocation",
        ]

    def test_late_seller_actions(self):
        actions = determine_resolution_actions(
            PrimaryIssue.LATE_DELIVERY_SELLER, [], "action_required",
        )
        assert actions == ["refund_freight", "review_seller_handoff", "verify_refund_completion"]

    def test_late_logistics_actions(self):
        actions = determine_resolution_actions(
            PrimaryIssue.LATE_DELIVERY_LOGISTICS, [], "action_required",
        )
        assert actions == ["refund_freight", "review_carrier_delay", "verify_refund_completion"]

    def test_valid_split_no_verify_payment(self):
        """valid_split_payment should NOT add verify_payment_allocation."""
        actions = determine_resolution_actions(
            PrimaryIssue.VALID_SPLIT_PAYMENT, ["split_payment"], "no_action",
        )
        assert actions == ["explain_valid_split_payment"]
        assert "verify_payment_allocation" not in actions

    def test_max_5_actions(self):
        actions = determine_resolution_actions(
            PrimaryIssue.LATE_DELIVERY_SELLER,
            ["multi_seller_order", "split_payment"], "action_required",
        )
        assert len(actions) <= 5


# === RESPONSIBLE PARTIES TESTS ===

class TestResponsibleParties:
    def test_platform_for_canceled(self):
        parties = determine_responsible_parties(PrimaryIssue.CANCELED_ORDER_PAID, _delivery())
        assert len(parties) == 1
        assert parties[0].party_type == "platform"
        assert parties[0].party_id == "OLIST_PLATFORM"

    def test_seller_for_late_seller(self):
        parties = determine_responsible_parties(
            PrimaryIssue.LATE_DELIVERY_SELLER,
            _delivery(late_sellers=["S1", "S2"]),
        )
        assert len(parties) == 2
        assert all(p.party_type == "seller" for p in parties)

    def test_no_party_for_unsupported(self):
        parties = determine_responsible_parties(PrimaryIssue.UNSUPPORTED_LATE_CLAIM, _delivery())
        assert parties == []

    def test_seller_cap_3(self):
        parties = determine_responsible_parties(
            PrimaryIssue.LATE_DELIVERY_SELLER,
            _delivery(late_sellers=["S1", "S2", "S3", "S4"]),
        )
        assert len(parties) == 3


# === EVIDENCE TESTS ===

class TestEvidence:
    def test_basic_structure(self):
        ev = build_evidence_ids("ORD_001", ["ORD_001:1"], ["ORD_001:1"], ["S1"], "CODE")
        assert ev[0] == "order:ORD_001"
        assert ev[1] == "item:ORD_001:1"
        assert ev[2] == "payment:ORD_001:1"
        assert ev[3] == "seller:S1"
        assert ev[4] == "policy:CODE"

    def test_no_seller_evidence_when_no_responsible(self):
        ev = build_evidence_ids("ORD_001", ["ORD_001:1"], ["ORD_001:1"], [], "CODE")
        assert not any(e.startswith("seller:") for e in ev)

    def test_max_20(self):
        items = [f"ORD:i{i}" for i in range(15)]
        payments = [f"ORD:p{i}" for i in range(10)]
        ev = build_evidence_ids("ORD", items, payments, ["S1"], "CODE")
        assert len(ev) <= 20


# === FULL EVALUATE TESTS ===

class TestEvaluate:
    def test_canceled_order(self):
        result = evaluate(
            _order("canceled"), _order_product(items=2),
            _payment(total=Decimal("100.00")), _delivery(), _customer(),
        )
        assert result.primary_issue == "canceled_order_paid"
        assert result.case_status == "action_required"
        assert result.recommended_refund_brl == Decimal("100.00")

    def test_unsupported_claim(self):
        result = evaluate(
            _order("delivered"), _order_product(items=1, sellers=1, categories=1),
            _payment(count=1), _delivery(variance=Decimal("-5.00")), _customer(),
        )
        assert result.primary_issue == "unsupported_late_claim"
        assert result.case_status == "no_action"
        assert result.recommended_refund_brl == Decimal("0.00")
