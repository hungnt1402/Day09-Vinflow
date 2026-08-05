"""Customer Agent module for investigating customer identity and history."""

from typing import Optional
from vinflow.domain.agents import CustomerAgentProtocol, LLMClientProtocol
from vinflow.domain.case import CaseInput
from vinflow.domain.handoffs import CustomerHandoff
from vinflow.domain.repository import RepositoryProtocol


class CustomerAgent(CustomerAgentProtocol):
    """Investigates customer identity and historical orders."""

    async def investigate(
        self,
        case: CaseInput,
        repository: RepositoryProtocol,
        llm: Optional[LLMClientProtocol] = None,
    ) -> CustomerHandoff:
        """Investigate customer context for a given dispute case.
        
        Args:
            case: Input dispute case.
            repository: Repository for data lookups.
            llm: Optional LLM client for structured output generation / validation.
            
        Returns:
            CustomerHandoff object containing customer_unique_id and related_order_ids.
        """
        claimed_order_id = case.customer_request.claimed_order_id
        order = repository.get_order(claimed_order_id)
        warnings = []

        if not order:
            return CustomerHandoff(
                case_id=case.case_id,
                claimed_order_id=claimed_order_id,
                customer_unique_id="UNKNOWN",
                is_repeat_customer=False,
                related_order_ids=[],
                source_refs=[],
                warnings=[f"Claimed order {claimed_order_id} not found in repository."],
            )

        customer = repository.get_customer(order.customer_id)
        if not customer:
            return CustomerHandoff(
                case_id=case.case_id,
                claimed_order_id=claimed_order_id,
                customer_unique_id="UNKNOWN",
                is_repeat_customer=False,
                related_order_ids=[],
                source_refs=[f"order:{claimed_order_id}"],
                warnings=[f"Customer record for customer_id {order.customer_id} not found."],
            )

        customer_unique_id = customer.customer_unique_id
        all_customer_orders = repository.get_customer_orders(customer_unique_id)

        # Filter out claimed order from history
        historical_orders = [o for o in all_customer_orders if o.order_id != claimed_order_id]

        # Stable first 5 related orders
        related_order_ids = [o.order_id for o in historical_orders[:5]]
        is_repeat_customer = len(related_order_ids) > 0

        source_refs = [
            f"order:{claimed_order_id}",
            f"customer:{customer.customer_id}",
        ]

        return CustomerHandoff(
            case_id=case.case_id,
            claimed_order_id=claimed_order_id,
            customer_unique_id=customer_unique_id,
            is_repeat_customer=is_repeat_customer,
            related_order_ids=related_order_ids,
            source_refs=source_refs,
            warnings=warnings,
        )
