"""
Policy Agent — LLM-backed wrapper with deterministic cross-check.

Flow:
1. Build payload from 4 typed handoffs
2. Call LLM with structured output -> PolicyDecision
3. Compare LLM output vs canonical (ec_policy_v2.evaluate)
4. If mismatch: retry once with diff feedback
5. If persistent mismatch: canonical override (emit trace event)

The deterministic engine ALWAYS wins. LLM is used for reasoning/audit trail
but cannot override canonical facts.

Owner: Nguyễn Xuân Quân (M4) — Package T30
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Optional, Protocol

from vinflow.policy.ec_policy_v2 import (
    OrderInfo, OrderProductInfo, PaymentInfo, DeliveryInfo, CustomerInfo,
    PolicyDecisionResult, evaluate as canonical_evaluate,
)


# ---------------------------------------------------------------------------
# Protocols (will be replaced by T00 contracts after merge)
# ---------------------------------------------------------------------------

class LLMClientProtocol(Protocol):
    """Minimal LLM client interface matching T00 contract."""
    async def parse(
        self,
        agent_name: str,
        system_prompt: str,
        payload: dict,
        response_model: type,
    ) -> Any: ...


class TraceWriterProtocol(Protocol):
    """Minimal trace writer interface."""
    async def emit(self, event: dict) -> None: ...


# ---------------------------------------------------------------------------
# System Prompt
# ---------------------------------------------------------------------------

POLICY_SYSTEM_PROMPT = """You are the Policy Agent in a multi-agent e-commerce dispute resolution system.

Your task: Given investigation results from Customer, Order/Product, Payment, and Delivery agents,
apply EC_POLICY_V2 rules to determine the case resolution.

## Primary Issue Rules (apply in STRICT priority order, stop at first match):
1. canceled_order_paid: order_status=canceled AND total_payment > 0
2. unavailable_order_paid: order_status=unavailable AND total_payment > 0
3. late_delivery_seller: delivered after estimated AND at least one seller had late handoff
4. late_delivery_logistics: delivered after estimated AND no seller had late handoff
5. valid_split_payment: >=2 payment rows AND payment matches item+freight within 0.10 BRL
6. unsupported_late_claim: delivery not late AND payment reconciled

## Secondary Issues (fixed order, include ALL that apply):
1. multi_item_order (>=2 items), 2. multi_seller_order (>=2 sellers),
3. split_payment (>=2 payments), 4. repeat_customer (has other orders),
5. multiple_categories (>=2 categories)

## Root Cause Codes:
- canceled -> ORDER_CANCELED_AFTER_PAYMENT
- unavailable -> ORDER_UNAVAILABLE_AFTER_PAYMENT
- late_seller -> SELLER_HANDOFF_AFTER_LIMIT
- late_logistics -> CARRIER_DELIVERED_AFTER_ESTIMATE
- valid_split -> MULTIPLE_PAYMENTS_RECONCILED
- unsupported -> DELIVERY_WITHIN_ESTIMATE

## Responsible Parties:
- canceled/unavailable -> platform/OLIST_PLATFORM
- late_seller -> seller/<seller_ids with late handoff>
- late_logistics -> logistics_provider/LOGISTICS_PROVIDER
- valid_split/unsupported -> none

## Refund:
- canceled/unavailable -> total payment
- late_seller/late_logistics -> total freight
- valid_split/unsupported -> 0

## Actions (fixed order):
1. Main action of primary
2. review_seller_handoff (late_seller) OR review_carrier_delay (late_logistics)
3. verify_refund_completion (if refund > 0)
4. coordinate_multi_seller_case (if multi_seller_order)
5. verify_payment_allocation (if split_payment, UNLESS primary=valid_split_payment)

Respond with the structured PolicyDecision. Be precise with enums and values."""


# ---------------------------------------------------------------------------
# Diff computation for retry feedback
# ---------------------------------------------------------------------------

def _compute_diff(canonical: PolicyDecisionResult, llm_result: dict) -> list[str]:
    """Compare canonical vs LLM result, return list of mismatch descriptions."""
    diffs = []

    if llm_result.get("primary_issue") != canonical.primary_issue:
        diffs.append(
            f"primary_issue: LLM={llm_result.get('primary_issue')}, "
            f"canonical={canonical.primary_issue}"
        )

    llm_secondary = llm_result.get("secondary_issues", [])
    if llm_secondary != canonical.secondary_issues:
        diffs.append(
            f"secondary_issues: LLM={llm_secondary}, "
            f"canonical={canonical.secondary_issues}"
        )

    if llm_result.get("case_status") != canonical.case_status:
        diffs.append(
            f"case_status: LLM={llm_result.get('case_status')}, "
            f"canonical={canonical.case_status}"
        )

    llm_actions = llm_result.get("resolution_actions", [])
    if llm_actions != canonical.resolution_actions:
        diffs.append(
            f"resolution_actions: LLM={llm_actions}, "
            f"canonical={canonical.resolution_actions}"
        )

    return diffs


# ---------------------------------------------------------------------------
# Payload builder
# ---------------------------------------------------------------------------

def _build_payload(
    case_id: str,
    claimed_order_id: str,
    order: OrderInfo,
    order_product: OrderProductInfo,
    payment: PaymentInfo,
    delivery: DeliveryInfo,
    customer: CustomerInfo,
) -> dict:
    """Build the LLM payload from typed handoffs."""
    return {
        "case_id": case_id,
        "claimed_order_id": claimed_order_id,
        "order": {
            "order_id": order.order_id,
            "order_status": order.order_status,
        },
        "order_product": {
            "item_count": order_product.item_count,
            "unique_seller_count": order_product.unique_seller_count,
            "unique_category_count": order_product.unique_category_count,
            "item_ids": order_product.item_ids,
            "seller_ids": order_product.seller_ids,
        },
        "payment": {
            "payment_total_brl": str(payment.payment_total_brl),
            "freight_total_brl": str(payment.freight_total_brl),
            "expected_total_brl": str(payment.expected_total_brl) if payment.expected_total_brl is not None else None,
            "difference_brl": str(payment.difference_brl) if payment.difference_brl is not None else None,
            "reconciled": payment.reconciled,
            "payment_count": payment.payment_count,
        },
        "delivery": {
            "delivery_variance_hours": str(delivery.delivery_variance_hours) if delivery.delivery_variance_hours is not None else None,
            "late_handoff_seller_ids": delivery.late_handoff_seller_ids,
        },
        "customer": {
            "customer_unique_id": customer.customer_unique_id,
            "related_order_count": len(customer.related_order_ids),
        },
    }


# ---------------------------------------------------------------------------
# Policy Agent
# ---------------------------------------------------------------------------

@dataclass
class PolicyAgentResult:
    """Result of policy agent execution."""
    decision: PolicyDecisionResult
    source: str  # "match", "retry_match", "canonical_override"
    llm_attempts: int
    diffs: list[str] = field(default_factory=list)


class PolicyAgent:
    """
    Policy Agent implementation.

    Signature (matches T00 contract):
        PolicyAgent.decide(case, customer, order_product, payment, delivery, llm)
            -> PolicyDecision
    """

    MAX_ATTEMPTS = 2

    async def decide(
        self,
        case_id: str,
        claimed_order_id: str,
        order: OrderInfo,
        order_product: OrderProductInfo,
        payment: PaymentInfo,
        delivery: DeliveryInfo,
        customer: CustomerInfo,
        llm: LLMClientProtocol,
        trace_writer: Optional[TraceWriterProtocol] = None,
    ) -> PolicyAgentResult:
        """
        Execute policy decision with LLM + deterministic cross-check.

        1. Compute canonical result (deterministic, always correct)
        2. Ask LLM for its decision (structured output)
        3. Compare; if match -> done
        4. If mismatch -> retry with diff feedback
        5. If still mismatch -> canonical override
        """
        # Step 1: Canonical ground truth
        canonical = canonical_evaluate(
            order=order,
            order_product=order_product,
            payment=payment,
            delivery=delivery,
            customer=customer,
        )

        # Step 2: LLM attempt 1
        payload = _build_payload(
            case_id, claimed_order_id,
            order, order_product, payment, delivery, customer,
        )

        try:
            llm_result = await llm.parse(
                agent_name="policy_agent",
                system_prompt=POLICY_SYSTEM_PROMPT,
                payload=payload,
                response_model=dict,  # Will use PolicyDecision from T00 contracts
            )
        except Exception:
            # LLM failure -> use canonical directly
            if trace_writer:
                await trace_writer.emit({
                    "case_id": case_id,
                    "agent": "policy_agent",
                    "event_type": "llm_error",
                    "attempt": 1,
                })
            return PolicyAgentResult(
                decision=canonical, source="canonical_override",
                llm_attempts=1, diffs=["LLM call failed"],
            )

        # Step 3: Compare
        diffs = _compute_diff(canonical, llm_result)
        if not diffs:
            return PolicyAgentResult(
                decision=canonical, source="match", llm_attempts=1,
            )

        # Step 4: Retry with diff feedback
        retry_payload = {
            **payload,
            "correction_feedback": {
                "mismatches": diffs,
                "instruction": "Your previous answer had mismatches with the canonical policy engine. "
                               "Please re-evaluate using the exact rules. The canonical values are correct.",
            },
        }

        try:
            llm_result_2 = await llm.parse(
                agent_name="policy_agent",
                system_prompt=POLICY_SYSTEM_PROMPT,
                payload=retry_payload,
                response_model=dict,
            )
            diffs_2 = _compute_diff(canonical, llm_result_2)
            if not diffs_2:
                return PolicyAgentResult(
                    decision=canonical, source="retry_match", llm_attempts=2,
                )
        except Exception:
            diffs_2 = diffs  # Treat as persistent mismatch

        # Step 5: Canonical override
        if trace_writer:
            await trace_writer.emit({
                "case_id": case_id,
                "agent": "policy_agent",
                "event_type": "canonical_override",
                "attempt": 2,
                "diffs": diffs_2 if diffs_2 else diffs,
            })

        return PolicyAgentResult(
            decision=canonical, source="canonical_override",
            llm_attempts=2, diffs=diffs_2 if diffs_2 else diffs,
        )
