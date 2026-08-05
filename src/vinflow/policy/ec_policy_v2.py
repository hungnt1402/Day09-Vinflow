"""
EC_POLICY_V2 — Pure deterministic policy engine.

This module contains NO LLM calls and NO CSV access.
It operates entirely on typed handoff data passed in by the Coordinator.

All monetary calculations use Decimal for exact arithmetic.
All time calculations use total seconds / 3600, rounded to 2 decimal places
with ROUND_HALF_UP.

Owner: Nguyễn Xuân Quân (M4) — Package T30
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# Enums & Constants
# ---------------------------------------------------------------------------

class PrimaryIssue(str, Enum):
    CANCELED_ORDER_PAID = "canceled_order_paid"
    UNAVAILABLE_ORDER_PAID = "unavailable_order_paid"
    LATE_DELIVERY_SELLER = "late_delivery_seller"
    LATE_DELIVERY_LOGISTICS = "late_delivery_logistics"
    VALID_SPLIT_PAYMENT = "valid_split_payment"
    UNSUPPORTED_LATE_CLAIM = "unsupported_late_claim"


class SecondaryIssue(str, Enum):
    MULTI_ITEM_ORDER = "multi_item_order"
    MULTI_SELLER_ORDER = "multi_seller_order"
    SPLIT_PAYMENT = "split_payment"
    REPEAT_CUSTOMER = "repeat_customer"
    MULTIPLE_CATEGORIES = "multiple_categories"


class RootCauseCode(str, Enum):
    SELLER_HANDOFF_AFTER_LIMIT = "SELLER_HANDOFF_AFTER_LIMIT"
    CARRIER_DELIVERED_AFTER_ESTIMATE = "CARRIER_DELIVERED_AFTER_ESTIMATE"
    ORDER_CANCELED_AFTER_PAYMENT = "ORDER_CANCELED_AFTER_PAYMENT"
    ORDER_UNAVAILABLE_AFTER_PAYMENT = "ORDER_UNAVAILABLE_AFTER_PAYMENT"
    MULTIPLE_PAYMENTS_RECONCILED = "MULTIPLE_PAYMENTS_RECONCILED"
    DELIVERY_WITHIN_ESTIMATE = "DELIVERY_WITHIN_ESTIMATE"


class CaseStatus(str, Enum):
    ACTION_REQUIRED = "action_required"
    NO_ACTION = "no_action"


# Mapping: primary issue -> root cause code
PRIMARY_TO_ROOT_CAUSE: dict[PrimaryIssue, RootCauseCode] = {
    PrimaryIssue.CANCELED_ORDER_PAID: RootCauseCode.ORDER_CANCELED_AFTER_PAYMENT,
    PrimaryIssue.UNAVAILABLE_ORDER_PAID: RootCauseCode.ORDER_UNAVAILABLE_AFTER_PAYMENT,
    PrimaryIssue.LATE_DELIVERY_SELLER: RootCauseCode.SELLER_HANDOFF_AFTER_LIMIT,
    PrimaryIssue.LATE_DELIVERY_LOGISTICS: RootCauseCode.CARRIER_DELIVERED_AFTER_ESTIMATE,
    PrimaryIssue.VALID_SPLIT_PAYMENT: RootCauseCode.MULTIPLE_PAYMENTS_RECONCILED,
    PrimaryIssue.UNSUPPORTED_LATE_CLAIM: RootCauseCode.DELIVERY_WITHIN_ESTIMATE,
}

# Mapping: primary issue -> main action
PRIMARY_TO_MAIN_ACTION: dict[PrimaryIssue, str] = {
    PrimaryIssue.CANCELED_ORDER_PAID: "issue_full_refund",
    PrimaryIssue.UNAVAILABLE_ORDER_PAID: "issue_full_refund",
    PrimaryIssue.LATE_DELIVERY_SELLER: "refund_freight",
    PrimaryIssue.LATE_DELIVERY_LOGISTICS: "refund_freight",
    PrimaryIssue.VALID_SPLIT_PAYMENT: "explain_valid_split_payment",
    PrimaryIssue.UNSUPPORTED_LATE_CLAIM: "reject_late_refund",
}

# Priority order of secondary issues (fixed by README)
SECONDARY_ISSUE_ORDER = [
    SecondaryIssue.MULTI_ITEM_ORDER,
    SecondaryIssue.MULTI_SELLER_ORDER,
    SecondaryIssue.SPLIT_PAYMENT,
    SecondaryIssue.REPEAT_CUSTOMER,
    SecondaryIssue.MULTIPLE_CATEGORIES,
]

TWO_PLACES = Decimal("0.01")
TOLERANCE_BRL = Decimal("0.10")


# ---------------------------------------------------------------------------
# Input data containers (temporary; will be replaced by T00 contracts)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class OrderInfo:
    """Minimal order info needed by policy engine."""
    order_id: str
    order_status: str  # e.g. "delivered", "canceled", "unavailable"


@dataclass(frozen=True)
class SellerHandoffInfo:
    """Per-seller handoff analysis from Delivery Agent."""
    seller_id: str
    shipping_limit_at: Optional[str]
    handoff_variance_hours: Optional[Decimal]
    late_handoff: bool


@dataclass(frozen=True)
class DeliveryInfo:
    """Delivery analysis data from Delivery Agent."""
    delivered_at: Optional[str]
    estimated_delivery_at: Optional[str]
    carrier_handoff_at: Optional[str]
    delivery_variance_hours: Optional[Decimal]
    seller_handoff_analysis: list[SellerHandoffInfo] = field(default_factory=list)
    late_handoff_seller_ids: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class PaymentInfo:
    """Payment reconciliation data from Payment Agent."""
    payment_total_brl: Decimal
    item_total_brl: Decimal
    freight_total_brl: Decimal
    expected_total_brl: Optional[Decimal]  # null for no-item orders
    difference_brl: Optional[Decimal]      # null for no-item orders
    reconciled: Optional[bool]             # null for no-item orders
    payment_count: int                     # number of payment rows
    payment_types: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class OrderProductInfo:
    """Order/product data from Order & Product Agent."""
    item_count: int
    unique_seller_count: int
    unique_category_count: int
    item_ids: list[str] = field(default_factory=list)      # "order_id:item_id"
    seller_ids: list[str] = field(default_factory=list)     # all sellers (deduped, stable)
    product_ids: list[str] = field(default_factory=list)
    category_names: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class CustomerInfo:
    """Customer context from Customer Agent."""
    customer_unique_id: str
    related_order_ids: list[str] = field(default_factory=list)  # excludes claimed


# ---------------------------------------------------------------------------
# Output containers
# ---------------------------------------------------------------------------

@dataclass
class ResponsibleParty:
    party_type: str   # "seller", "logistics_provider", "platform"
    party_id: str     # seller_id, "LOGISTICS_PROVIDER", "OLIST_PLATFORM"


@dataclass
class RankedCause:
    cause_code: str
    rank: int


@dataclass
class PolicyDecisionResult:
    """Complete policy decision output."""
    primary_issue: str
    secondary_issues: list[str]
    case_status: str
    confidence: float
    root_cause_analysis: list[RankedCause]
    responsible_parties: list[ResponsibleParty]
    recommended_refund_brl: Decimal
    resolution_actions: list[str]
    evidence_ids: list[str]


# ---------------------------------------------------------------------------
# Core Policy Engine
# ---------------------------------------------------------------------------

def _quantize(value: Decimal) -> Decimal:
    """Round to 2 decimal places using ROUND_HALF_UP."""
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def determine_primary_issue(
    order: OrderInfo,
    payment: PaymentInfo,
    delivery: DeliveryInfo,
) -> PrimaryIssue:
    """
    Determine the primary issue by applying EC_POLICY_V2 rules
    in strict priority order. Stops at the first matching rule.
    """
    # Rule 1: canceled_order_paid
    if order.order_status == "canceled" and payment.payment_total_brl > 0:
        return PrimaryIssue.CANCELED_ORDER_PAID

    # Rule 2: unavailable_order_paid
    if order.order_status == "unavailable" and payment.payment_total_brl > 0:
        return PrimaryIssue.UNAVAILABLE_ORDER_PAID

    # Rule 3: late_delivery_seller
    # Delivered after estimated date AND carrier received after >= 1 shipping_limit_date
    if (delivery.delivery_variance_hours is not None
            and delivery.delivery_variance_hours > 0
            and len(delivery.late_handoff_seller_ids) > 0):
        return PrimaryIssue.LATE_DELIVERY_SELLER

    # Rule 4: late_delivery_logistics
    # Delivered after estimated date AND no seller handed off late
    if (delivery.delivery_variance_hours is not None
            and delivery.delivery_variance_hours > 0
            and len(delivery.late_handoff_seller_ids) == 0):
        return PrimaryIssue.LATE_DELIVERY_LOGISTICS

    # Rule 5: valid_split_payment
    # >= 2 payment rows AND payment total matches (item+freight) within 0.10 BRL
    if payment.payment_count >= 2 and payment.reconciled is True:
        return PrimaryIssue.VALID_SPLIT_PAYMENT

    # Rule 6: unsupported_late_claim
    # Delivery not late AND payment reconciled
    return PrimaryIssue.UNSUPPORTED_LATE_CLAIM


def determine_secondary_issues(
    order_product: OrderProductInfo,
    payment: PaymentInfo,
    customer: CustomerInfo,
) -> list[str]:
    """
    Determine secondary issues in the fixed order defined by README.
    Returns list of issue strings, maintaining the required order.
    """
    issues: list[str] = []

    # 1. multi_item_order: >= 2 item rows
    if order_product.item_count >= 2:
        issues.append(SecondaryIssue.MULTI_ITEM_ORDER.value)

    # 2. multi_seller_order: >= 2 unique sellers
    if order_product.unique_seller_count >= 2:
        issues.append(SecondaryIssue.MULTI_SELLER_ORDER.value)

    # 3. split_payment: >= 2 payment rows
    if payment.payment_count >= 2:
        issues.append(SecondaryIssue.SPLIT_PAYMENT.value)

    # 4. repeat_customer: same customer_unique_id has other orders
    if len(customer.related_order_ids) > 0:
        issues.append(SecondaryIssue.REPEAT_CUSTOMER.value)

    # 5. multiple_categories: >= 2 unique categories
    if order_product.unique_category_count >= 2:
        issues.append(SecondaryIssue.MULTIPLE_CATEGORIES.value)

    return issues


def determine_responsible_parties(
    primary: PrimaryIssue,
    delivery: DeliveryInfo,
) -> list[ResponsibleParty]:
    """
    Determine the responsible parties based on the primary issue.
    For late_delivery_seller, responsible parties are the specific
    sellers who had late handoffs.
    """
    if primary in (PrimaryIssue.CANCELED_ORDER_PAID, PrimaryIssue.UNAVAILABLE_ORDER_PAID):
        return [ResponsibleParty(party_type="platform", party_id="OLIST_PLATFORM")]

    if primary == PrimaryIssue.LATE_DELIVERY_SELLER:
        # Only sellers who had late handoffs are responsible
        parties = []
        for seller_id in delivery.late_handoff_seller_ids:
            parties.append(ResponsibleParty(party_type="seller", party_id=seller_id))
        return parties[:3]  # Cap at 3 responsible parties

    if primary == PrimaryIssue.LATE_DELIVERY_LOGISTICS:
        return [ResponsibleParty(party_type="logistics_provider", party_id="LOGISTICS_PROVIDER")]

    # valid_split_payment and unsupported_late_claim: no responsible party
    return []


def calculate_refund(
    primary: PrimaryIssue,
    payment: PaymentInfo,
) -> Decimal:
    """
    Calculate the recommended refund amount based on primary issue.
    All amounts are quantized to 2 decimal places with ROUND_HALF_UP.
    """
    if primary in (PrimaryIssue.CANCELED_ORDER_PAID, PrimaryIssue.UNAVAILABLE_ORDER_PAID):
        # Full payment refund
        return _quantize(payment.payment_total_brl)

    if primary in (PrimaryIssue.LATE_DELIVERY_SELLER, PrimaryIssue.LATE_DELIVERY_LOGISTICS):
        # Total freight refund
        return _quantize(payment.freight_total_brl)

    # valid_split_payment, unsupported_late_claim: no refund
    return Decimal("0.00")


def determine_case_status(refund: Decimal) -> str:
    """action_required when refund > 0, else no_action."""
    if refund > 0:
        return CaseStatus.ACTION_REQUIRED.value
    return CaseStatus.NO_ACTION.value


def determine_resolution_actions(
    primary: PrimaryIssue,
    secondary_issues: list[str],
    case_status: str,
) -> list[str]:
    """
    Build the resolution actions list in the fixed order:
    1. Main action of primary
    2. review_seller_handoff OR review_carrier_delay (for late deliveries)
    3. verify_refund_completion (if case_status = action_required)
    4. coordinate_multi_seller_case (if multi_seller_order in secondary)
    5. verify_payment_allocation (if split_payment in secondary,
       UNLESS primary is valid_split_payment)

    Max 5 actions total.
    """
    actions: list[str] = []

    # 1. Main action
    actions.append(PRIMARY_TO_MAIN_ACTION[primary])

    # 2. Review action for late deliveries
    if primary == PrimaryIssue.LATE_DELIVERY_SELLER:
        actions.append("review_seller_handoff")
    elif primary == PrimaryIssue.LATE_DELIVERY_LOGISTICS:
        actions.append("review_carrier_delay")

    # 3. verify_refund_completion if action_required
    if case_status == CaseStatus.ACTION_REQUIRED.value:
        actions.append("verify_refund_completion")

    # 4. coordinate_multi_seller_case
    if SecondaryIssue.MULTI_SELLER_ORDER.value in secondary_issues:
        actions.append("coordinate_multi_seller_case")

    # 5. verify_payment_allocation (NOT for valid_split_payment primary)
    if (SecondaryIssue.SPLIT_PAYMENT.value in secondary_issues
            and primary != PrimaryIssue.VALID_SPLIT_PAYMENT):
        actions.append("verify_payment_allocation")

    return actions[:5]  # Cap at 5


def build_root_cause_analysis(primary: PrimaryIssue) -> list[RankedCause]:
    """Build ranked root causes. Currently each primary maps to exactly one."""
    root_cause = PRIMARY_TO_ROOT_CAUSE[primary]
    return [RankedCause(cause_code=root_cause.value, rank=1)]


def build_evidence_ids(
    order_id: str,
    affected_item_ids: list[str],
    affected_payment_ids: list[str],
    responsible_seller_ids: list[str],
    root_cause_code: str,
) -> list[str]:
    """
    Build evidence IDs in the required order:
    1. order:<order_id>
    2. item:<order_id>:<item_id> (from affected items, already capped)
    3. payment:<order_id>:<seq> (from affected payments, already capped)
    4. seller:<seller_id> (ONLY responsible sellers)
    5. policy:<root_cause_code>

    Max 20 evidence total.
    Reserve: order(1) + responsible sellers(max 3) + policy(1) = 5 always present.
    """
    evidence: list[str] = []

    # 1. Order evidence (always present)
    evidence.append(f"order:{order_id}")

    # 2. Item evidence (from affected_entities.item_ids, already capped at 5)
    for item_id in affected_item_ids:
        evidence.append(f"item:{item_id}")

    # 3. Payment evidence (from affected_entities.payment_ids, already capped at 5)
    for payment_id in affected_payment_ids:
        evidence.append(f"payment:{payment_id}")

    # 4. Seller evidence (ONLY responsible sellers, not all sellers)
    for seller_id in responsible_seller_ids:
        evidence.append(f"seller:{seller_id}")

    # 5. Policy evidence
    evidence.append(f"policy:{root_cause_code}")

    return evidence[:20]  # Cap at 20


# ---------------------------------------------------------------------------
# Main evaluation function
# ---------------------------------------------------------------------------

def evaluate(
    order: OrderInfo,
    order_product: OrderProductInfo,
    payment: PaymentInfo,
    delivery: DeliveryInfo,
    customer: CustomerInfo,
) -> PolicyDecisionResult:
    """
    Complete policy evaluation. Pure deterministic — no LLM, no I/O.

    This is the canonical ground truth that the Policy Agent's LLM output
    is compared against. In case of mismatch, this result always wins.

    Args:
        order: Order status info
        order_product: Item/seller/product/category info
        payment: Payment reconciliation data
        delivery: Delivery/handoff analysis data
        customer: Customer context with related orders

    Returns:
        PolicyDecisionResult with all fields populated.
    """
    # Step 1: Primary issue (strict priority order)
    primary = determine_primary_issue(order, payment, delivery)

    # Step 2: Secondary issues (fixed order)
    secondary_issues = determine_secondary_issues(order_product, payment, customer)

    # Step 3: Refund calculation
    refund = calculate_refund(primary, payment)

    # Step 4: Case status
    case_status = determine_case_status(refund)

    # Step 5: Responsible parties
    responsible_parties = determine_responsible_parties(primary, delivery)

    # Step 6: Root cause
    root_causes = build_root_cause_analysis(primary)

    # Step 7: Resolution actions (depends on primary, secondary, status)
    actions = determine_resolution_actions(primary, secondary_issues, case_status)

    # Step 8: Evidence IDs
    responsible_seller_ids = [p.party_id for p in responsible_parties if p.party_type == "seller"]
    evidence = build_evidence_ids(
        order_id=order.order_id,
        affected_item_ids=order_product.item_ids[:5],       # Already capped by presentation
        affected_payment_ids=[],  # Will be filled from PaymentHandoff affected payment_ids
        responsible_seller_ids=responsible_seller_ids,
        root_cause_code=root_causes[0].cause_code,
    )

    return PolicyDecisionResult(
        primary_issue=primary.value,
        secondary_issues=secondary_issues,
        case_status=case_status,
        confidence=1.0,  # Full confidence when deterministic verifier passes
        root_cause_analysis=root_causes,
        responsible_parties=responsible_parties,
        recommended_refund_brl=refund,
        resolution_actions=actions,
        evidence_ids=evidence,
    )
