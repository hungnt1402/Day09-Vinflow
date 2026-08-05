"""Payment Reconciliation Agent module for payment audit and reconciliation."""

from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional
from vinflow.domain.agents import LLMClientProtocol, PaymentAgentProtocol
from vinflow.domain.case import CaseInput
from vinflow.domain.handoffs import PaymentHandoff
from vinflow.domain.repository import RepositoryProtocol

TWO_PLACES = Decimal("0.01")
TOLERANCE = Decimal("0.10")


class PaymentAgent(PaymentAgentProtocol):
    """Reconciles order payments against item prices and freight values."""

    async def investigate(
        self,
        case: CaseInput,
        repository: RepositoryProtocol,
        llm: Optional[LLMClientProtocol] = None,
    ) -> PaymentHandoff:
        """Perform payment reconciliation for a dispute case.
        
        Args:
            case: Input dispute case.
            repository: Repository for data lookups.
            llm: Optional LLM client for structured response generation.
            
        Returns:
            PaymentHandoff object containing detailed reconciliation results.
        """
        claimed_order_id = case.customer_request.claimed_order_id
        items = repository.get_items(claimed_order_id)
        payments = repository.get_payments(claimed_order_id)

        # Sort payments by payment_sequential for stable processing
        payments_sorted = sorted(payments, key=lambda p: p.payment_sequential)

        # Payment total
        raw_payment_sum = sum((p.payment_value for p in payments_sorted), Decimal("0.00"))
        payment_total_brl = raw_payment_sum.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)

        # Presentation IDs capped at 5
        payment_ids = [f"{claimed_order_id}:{p.payment_sequential}" for p in payments_sorted[:5]]

        # Unique payment types in stable order of appearance
        payment_types: List[str] = []
        for p in payments_sorted:
            if p.payment_type not in payment_types:
                payment_types.append(p.payment_type)

        warnings: List[str] = []

        if len(items) == 0:
            # No-item case null contracts: item_total=0.0, freight_total=0.0, expected=null, diff=null, reconciled=null
            item_total_brl: Optional[Decimal] = Decimal("0.00")
            freight_total_brl: Optional[Decimal] = Decimal("0.00")
            expected_total_brl: Optional[Decimal] = None
            difference_brl: Optional[Decimal] = None
            reconciled: Optional[bool] = None
        else:
            items_sorted = sorted(items, key=lambda i: i.order_item_id)
            raw_item_sum = sum((i.price for i in items_sorted), Decimal("0.00"))
            raw_freight_sum = sum((i.freight_value for i in items_sorted), Decimal("0.00"))

            item_total_brl = raw_item_sum.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
            freight_total_brl = raw_freight_sum.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)

            expected_total_brl = (item_total_brl + freight_total_brl).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
            difference_brl = (payment_total_brl - expected_total_brl).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
            reconciled = abs(difference_brl) <= TOLERANCE

        source_refs = [f"order:{claimed_order_id}"] + payment_ids

        return PaymentHandoff(
            case_id=case.case_id,
            claimed_order_id=claimed_order_id,
            currency="BRL",
            item_total_brl=item_total_brl,
            freight_total_brl=freight_total_brl,
            expected_total_brl=expected_total_brl,
            payment_total_brl=payment_total_brl,
            difference_brl=difference_brl,
            reconciled=reconciled,
            payment_types=payment_types,
            payment_ids=payment_ids,
            source_refs=source_refs,
            warnings=warnings,
        )
