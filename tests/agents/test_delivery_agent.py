from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional, Type, TypeVar
import pytest
from pydantic import BaseModel

from vinflow.agents.delivery_agent import DeliveryAgent, DeliveryLLMResponse, calculate_variance_hours, parse_csv_datetime
from vinflow.domain.case import CaseInput, CustomerRequest, InvestigationScope
from vinflow.domain.handoffs import SellerHandoffAnalysis
from vinflow.domain.repository import (
    CustomerRecord,
    ItemRecord,
    OrderRecord,
    PaymentRecord,
    ProductRecord,
    SellerRecord,
)

T = TypeVar("T", bound=BaseModel)


class MockLLMClient:
    def __init__(self, should_fail: bool = False):
        self.should_fail = should_fail
        self.calls: List[Dict[str, Any]] = []

    async def parse(
        self,
        agent_name: str,
        system_prompt: str,
        payload: Dict[str, Any],
        response_model: Type[T],
    ) -> T:
        self.calls.append({
            "agent_name": agent_name,
            "system_prompt": system_prompt,
            "payload": payload,
        })
        if self.should_fail:
            raise RuntimeError("LLM failure")

        return DeliveryLLMResponse(
            analysis_summary="Analyzed delivery.",
            delivered_at=payload["delivered_at"],
            estimated_delivery_at=payload["estimated_delivery_at"],
            carrier_handoff_at=payload["carrier_handoff_at"],
            delivery_variance_hours=payload["canonical_facts"]["delivery_variance_hours"],
            seller_handoff_analysis=[],
            late_handoff_seller_ids=payload["canonical_facts"]["late_handoff_seller_ids"],
            is_delivered_late=payload["canonical_facts"]["is_delivered_late"],
            has_late_seller=payload["canonical_facts"]["has_late_seller"],
            is_logistics_late=payload["canonical_facts"]["is_logistics_late"],
        )  # type: ignore


class MockRepository:
    def __init__(
        self,
        order: Optional[OrderRecord] = None,
        items: Optional[List[ItemRecord]] = None,
    ):
        self.order = order
        self.items = items or []

    def get_order(self, order_id: str) -> Optional[OrderRecord]:
        if self.order and self.order.order_id == order_id:
            return self.order
        return None

    def get_items(self, order_id: str) -> List[ItemRecord]:
        return [it for it in self.items if it.order_id == order_id]

    def get_payments(self, order_id: str) -> List[PaymentRecord]:
        return []

    def get_customer(self, customer_id: str) -> Optional[CustomerRecord]:
        return None

    def get_customer_orders(self, customer_unique_id: str) -> List[OrderRecord]:
        return []

    def get_products(self, product_ids: List[str]) -> List[ProductRecord]:
        return []

    def get_sellers(self, seller_ids: List[str]) -> List[SellerRecord]:
        return []

    def evidence_exists(self, evidence_id: str) -> bool:
        return True


def create_sample_case(order_id: str = "ORD_001") -> CaseInput:
    return CaseInput(
        case_id="EC_001",
        customer_request=CustomerRequest(
            language="vi",
            message="Hãy kiểm tra giao hàng",
            claimed_order_id=order_id,
        ),
        investigation_scope=InvestigationScope(),
        policy_version="EC_POLICY_V2",
    )


@pytest.mark.asyncio
async def test_delivery_on_time():
    case = create_sample_case("ORD_ON_TIME")
    order = OrderRecord(
        order_id="ORD_ON_TIME",
        customer_id="CUST_1",
        order_status="delivered",
        order_delivered_customer_date="2018-03-25 10:00:00",
        order_estimated_delivery_date="2018-03-28 00:00:00",
        order_delivered_carrier_date="2018-03-15 12:00:00",
    )
    items = [
        ItemRecord(
            order_id="ORD_ON_TIME",
            order_item_id=1,
            product_id="PROD_1",
            seller_id="SELL_A",
            shipping_limit_date="2018-03-16 00:00:00",
            price=Decimal("100.00"),
            freight_value=Decimal("15.00"),
        )
    ]
    repo = MockRepository(order, items)
    llm = MockLLMClient()
    agent = DeliveryAgent()

    handoff = await agent.investigate(case, repo, llm)

    assert handoff.is_delivered_late is False
    assert handoff.has_late_seller is False
    assert handoff.is_logistics_late is False
    assert handoff.delivery_variance_hours == -62.0
    assert len(handoff.seller_handoff_analysis) == 1
    assert handoff.seller_handoff_analysis[0].late_handoff is False
    assert handoff.seller_handoff_analysis[0].handoff_variance_hours == -12.0


@pytest.mark.asyncio
async def test_delivery_seller_late():
    case = create_sample_case("ORD_SELLER_LATE")
    order = OrderRecord(
        order_id="ORD_SELLER_LATE",
        customer_id="CUST_2",
        order_status="delivered",
        order_delivered_customer_date="2018-03-31 15:23:33",
        order_estimated_delivery_date="2018-03-28 00:00:00",
        order_delivered_carrier_date="2018-03-15 21:33:51",
    )
    items = [
        ItemRecord(
            order_id="ORD_SELLER_LATE",
            order_item_id=1,
            product_id="PROD_1",
            seller_id="SELL_LATE",
            shipping_limit_date="2018-03-15 20:31:15",
            price=Decimal("194.00"),
            freight_value=Decimal("18.27"),
        )
    ]
    repo = MockRepository(order, items)
    llm = MockLLMClient()
    agent = DeliveryAgent()

    handoff = await agent.investigate(case, repo, llm)

    assert handoff.is_delivered_late is True
    assert handoff.delivery_variance_hours == 87.39
    assert handoff.has_late_seller is True
    assert handoff.late_handoff_seller_ids == ["SELL_LATE"]
    assert handoff.is_logistics_late is False

    analysis = handoff.seller_handoff_analysis[0]
    assert analysis.seller_id == "SELL_LATE"
    assert analysis.handoff_variance_hours == 1.04
    assert analysis.late_handoff is True


@pytest.mark.asyncio
async def test_delivery_logistics_late():
    case = create_sample_case("ORD_LOGISTICS_LATE")
    order = OrderRecord(
        order_id="ORD_LOGISTICS_LATE",
        customer_id="CUST_3",
        order_status="delivered",
        order_delivered_customer_date="2018-03-30 10:00:00",
        order_estimated_delivery_date="2018-03-28 00:00:00",
        order_delivered_carrier_date="2018-03-14 10:00:00",  # On time handoff
    )
    items = [
        ItemRecord(
            order_id="ORD_LOGISTICS_LATE",
            order_item_id=1,
            product_id="PROD_1",
            seller_id="SELL_GOOD",
            shipping_limit_date="2018-03-15 00:00:00",
            price=Decimal("50.00"),
            freight_value=Decimal("10.00"),
        )
    ]
    repo = MockRepository(order, items)
    llm = MockLLMClient()
    agent = DeliveryAgent()

    handoff = await agent.investigate(case, repo, llm)

    assert handoff.is_delivered_late is True
    assert handoff.has_late_seller is False
    assert handoff.is_logistics_late is True
    assert handoff.late_handoff_seller_ids == []
    assert handoff.seller_handoff_analysis[0].late_handoff is False


@pytest.mark.asyncio
async def test_delivery_multiple_items_earliest_limit():
    case = create_sample_case("ORD_MULTI_LIMIT")
    order = OrderRecord(
        order_id="ORD_MULTI_LIMIT",
        customer_id="CUST_4",
        order_status="delivered",
        order_delivered_customer_date="2018-03-20 00:00:00",
        order_estimated_delivery_date="2018-03-25 00:00:00",
        order_delivered_carrier_date="2018-03-16 10:00:00",
    )
    # 2 items for same seller with different limit dates: March 15 (earlier) and March 18 (later)
    items = [
        ItemRecord(
            order_id="ORD_MULTI_LIMIT",
            order_item_id=1,
            product_id="PROD_1",
            seller_id="SELL_SAME",
            shipping_limit_date="2018-03-18 00:00:00",
            price=Decimal("10.00"),
            freight_value=Decimal("2.00"),
        ),
        ItemRecord(
            order_id="ORD_MULTI_LIMIT",
            order_item_id=2,
            product_id="PROD_2",
            seller_id="SELL_SAME",
            shipping_limit_date="2018-03-15 00:00:00",  # Earliest limit!
            price=Decimal("10.00"),
            freight_value=Decimal("2.00"),
        ),
    ]
    repo = MockRepository(order, items)
    llm = MockLLMClient()
    agent = DeliveryAgent()

    handoff = await agent.investigate(case, repo, llm)

    # Carrier: March 16 10:00 vs Earliest limit: March 15 00:00 -> handoff_variance_hours = +34.00 (Late!)
    analysis = handoff.seller_handoff_analysis[0]
    assert analysis.shipping_limit_at == "2018-03-15 00:00:00"
    assert analysis.handoff_variance_hours == 34.0
    assert analysis.late_handoff is True


@pytest.mark.asyncio
async def test_delivery_missing_carrier_date():
    case = create_sample_case("ORD_NO_CARRIER")
    order = OrderRecord(
        order_id="ORD_NO_CARRIER",
        customer_id="CUST_5",
        order_status="canceled",
        order_delivered_customer_date=None,
        order_estimated_delivery_date="2018-03-25 00:00:00",
        order_delivered_carrier_date=None,
    )
    items = [
        ItemRecord(
            order_id="ORD_NO_CARRIER",
            order_item_id=1,
            product_id="PROD_1",
            seller_id="SELL_X",
            shipping_limit_date="2018-03-15 00:00:00",
            price=Decimal("10.00"),
            freight_value=Decimal("2.00"),
        )
    ]
    repo = MockRepository(order, items)
    llm = MockLLMClient()
    agent = DeliveryAgent()

    handoff = await agent.investigate(case, repo, llm)

    assert handoff.delivery_variance_hours is None
    assert handoff.is_delivered_late is False
    assert handoff.has_late_seller is False
    assert handoff.late_handoff_seller_ids == []
    analysis = handoff.seller_handoff_analysis[0]
    assert analysis.shipping_limit_at == "2018-03-15 00:00:00"
    assert analysis.handoff_variance_hours is None
    assert analysis.late_handoff is False


@pytest.mark.asyncio
async def test_delivery_no_items():
    case = create_sample_case("ORD_NO_ITEMS")
    order = OrderRecord(
        order_id="ORD_NO_ITEMS",
        customer_id="CUST_6",
        order_status="unavailable",
        order_delivered_customer_date=None,
        order_estimated_delivery_date="2018-03-25 00:00:00",
        order_delivered_carrier_date=None,
    )
    repo = MockRepository(order, items=[])
    llm = MockLLMClient()
    agent = DeliveryAgent()

    handoff = await agent.investigate(case, repo, llm)

    assert handoff.seller_handoff_analysis == []
    assert handoff.late_handoff_seller_ids == []
    assert handoff.is_delivered_late is False
    assert handoff.has_late_seller is False
    assert handoff.is_logistics_late is False
    assert handoff.delivery_variance_hours is None


def test_rounding_tie():
    # Test positive tie away from zero: 118.415 -> 118.42
    dt1 = datetime(2018, 3, 1, 0, 0, 0)
    dt2 = datetime(2018, 2, 24, 1, 35, 3, 400000)  # diff = 426296.6 seconds -> 118.4157... hours
    # Exact tie test: 426294 seconds / 3600 = 118.415 hours
    dt_base = datetime(2018, 1, 1, 0, 0, 0)
    dt_plus = datetime(2018, 1, 5, 22, 24, 54)  # 426294 seconds = 118.415 hours
    var_pos = calculate_variance_hours(dt_plus, dt_base)
    assert var_pos == 118.42

    # Negative tie away from zero: -118.415 -> -118.42
    var_neg = calculate_variance_hours(dt_base, dt_plus)
    assert var_neg == -118.42
