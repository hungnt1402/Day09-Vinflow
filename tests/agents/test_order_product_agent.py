from decimal import Decimal
from typing import Any, Dict, List, Optional, Type, TypeVar
import pytest
from pydantic import BaseModel

from vinflow.agents.order_product_agent import OrderProductAgent, OrderProductLLMResponse
from vinflow.domain.case import CaseInput, CustomerRequest, InvestigationScope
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
            raise RuntimeError("LLM service unavailable")

        # Mock structured response
        return OrderProductLLMResponse(
            analysis_summary="Analyzed order successfully.",
            item_ids=payload["canonical_facts"]["is_multi_item"] and ["item1"] or [],
            seller_ids=["seller1"],
            product_ids=["prod1"],
            category_names=["cat1"],
            has_items=payload["canonical_facts"]["has_items"],
            item_count=payload["canonical_facts"]["item_count"],
            seller_count=payload["canonical_facts"]["seller_count"],
            product_count=payload["canonical_facts"]["product_count"],
            category_count=payload["canonical_facts"]["category_count"],
            is_multi_item=payload["canonical_facts"]["is_multi_item"],
            is_multi_seller=payload["canonical_facts"]["is_multi_seller"],
            has_multiple_categories=payload["canonical_facts"]["has_multiple_categories"],
        )  # type: ignore


class MockRepository:
    def __init__(
        self,
        order: Optional[OrderRecord] = None,
        items: Optional[List[ItemRecord]] = None,
        products: Optional[List[ProductRecord]] = None,
        sellers: Optional[List[SellerRecord]] = None,
    ):
        self.order = order
        self.items = items or []
        self.products = {p.product_id: p for p in (products or [])}
        self.sellers = {s.seller_id: s for s in (sellers or [])}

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
        return [self.products[pid] for pid in product_ids if pid in self.products]

    def get_sellers(self, seller_ids: List[str]) -> List[SellerRecord]:
        return [self.sellers[sid] for sid in seller_ids if sid in self.sellers]

    def evidence_exists(self, evidence_id: str) -> bool:
        return True


def create_sample_case(order_id: str = "ORD_001") -> CaseInput:
    return CaseInput(
        case_id="EC_001",
        customer_request=CustomerRequest(
            language="vi",
            message="Hãy kiểm tra đơn hàng",
            claimed_order_id=order_id,
        ),
        investigation_scope=InvestigationScope(),
        policy_version="EC_POLICY_V2",
    )


@pytest.mark.asyncio
async def test_order_product_single_item():
    case = create_sample_case("ORD_SINGLE")
    order = OrderRecord(order_id="ORD_SINGLE", customer_id="CUST_1", order_status="delivered")
    items = [
        ItemRecord(
            order_id="ORD_SINGLE",
            order_item_id=1,
            product_id="PROD_A",
            seller_id="SELL_X",
            shipping_limit_date="2018-03-01 00:00:00",
            price=Decimal("100.00"),
            freight_value=Decimal("15.00"),
        )
    ]
    products = [ProductRecord(product_id="PROD_A", product_category_name="relogios_presentes")]
    sellers = [SellerRecord(seller_id="SELL_X")]

    repo = MockRepository(order, items, products, sellers)
    llm = MockLLMClient()
    agent = OrderProductAgent()

    handoff = await agent.investigate(case, repo, llm)

    assert handoff.case_id == "EC_001"
    assert handoff.claimed_order_id == "ORD_SINGLE"
    assert handoff.has_items is True
    assert handoff.item_count == 1
    assert handoff.seller_count == 1
    assert handoff.product_count == 1
    assert handoff.category_count == 1
    assert handoff.is_multi_item is False
    assert handoff.is_multi_seller is False
    assert handoff.has_multiple_categories is False
    assert handoff.item_ids == ["ORD_SINGLE:1"]
    assert handoff.seller_ids == ["SELL_X"]
    assert handoff.product_ids == ["PROD_A"]
    assert handoff.category_names == ["relogios_presentes"]


@pytest.mark.asyncio
async def test_order_product_multi_item_and_multi_seller():
    case = create_sample_case("ORD_MULTI")
    order = OrderRecord(order_id="ORD_MULTI", customer_id="CUST_2", order_status="delivered")
    items = [
        ItemRecord(
            order_id="ORD_MULTI",
            order_item_id=1,
            product_id="PROD_A",
            seller_id="SELL_X",
            shipping_limit_date="2018-03-01 00:00:00",
            price=Decimal("50.00"),
            freight_value=Decimal("10.00"),
        ),
        ItemRecord(
            order_id="ORD_MULTI",
            order_item_id=2,
            product_id="PROD_B",
            seller_id="SELL_Y",
            shipping_limit_date="2018-03-02 00:00:00",
            price=Decimal("75.00"),
            freight_value=Decimal("12.00"),
        ),
    ]
    products = [
        ProductRecord(product_id="PROD_A", product_category_name="eletronicos"),
        ProductRecord(product_id="PROD_B", product_category_name="informatica_acessorios"),
    ]
    sellers = [SellerRecord(seller_id="SELL_X"), SellerRecord(seller_id="SELL_Y")]

    repo = MockRepository(order, items, products, sellers)
    llm = MockLLMClient()
    agent = OrderProductAgent()

    handoff = await agent.investigate(case, repo, llm)

    assert handoff.has_items is True
    assert handoff.item_count == 2
    assert handoff.seller_count == 2
    assert handoff.product_count == 2
    assert handoff.category_count == 2
    assert handoff.is_multi_item is True
    assert handoff.is_multi_seller is True
    assert handoff.has_multiple_categories is True
    assert handoff.item_ids == ["ORD_MULTI:1", "ORD_MULTI:2"]
    assert handoff.seller_ids == ["SELL_X", "SELL_Y"]
    assert handoff.product_ids == ["PROD_A", "PROD_B"]
    assert handoff.category_names == ["eletronicos", "informatica_acessorios"]


@pytest.mark.asyncio
async def test_order_product_repeated_product():
    case = create_sample_case("ORD_REPEAT")
    order = OrderRecord(order_id="ORD_REPEAT", customer_id="CUST_3", order_status="delivered")
    items = [
        ItemRecord(
            order_id="ORD_REPEAT",
            order_item_id=1,
            product_id="PROD_A",
            seller_id="SELL_X",
            shipping_limit_date="2018-03-01 00:00:00",
            price=Decimal("30.00"),
            freight_value=Decimal("5.00"),
        ),
        ItemRecord(
            order_id="ORD_REPEAT",
            order_item_id=2,
            product_id="PROD_A",
            seller_id="SELL_X",
            shipping_limit_date="2018-03-01 00:00:00",
            price=Decimal("30.00"),
            freight_value=Decimal("5.00"),
        ),
    ]
    products = [ProductRecord(product_id="PROD_A", product_category_name="beleza_saude")]
    sellers = [SellerRecord(seller_id="SELL_X")]

    repo = MockRepository(order, items, products, sellers)
    llm = MockLLMClient()
    agent = OrderProductAgent()

    handoff = await agent.investigate(case, repo, llm)

    assert handoff.item_count == 2
    assert handoff.seller_count == 1
    assert handoff.product_count == 1
    assert handoff.category_count == 1
    assert handoff.is_multi_item is True
    assert handoff.is_multi_seller is False
    assert handoff.has_multiple_categories is False
    assert handoff.product_ids == ["PROD_A"]


@pytest.mark.asyncio
async def test_order_product_null_category():
    case = create_sample_case("ORD_NULL_CAT")
    order = OrderRecord(order_id="ORD_NULL_CAT", customer_id="CUST_4", order_status="delivered")
    items = [
        ItemRecord(
            order_id="ORD_NULL_CAT",
            order_item_id=1,
            product_id="PROD_NO_CAT",
            seller_id="SELL_X",
            shipping_limit_date="2018-03-01 00:00:00",
            price=Decimal("10.00"),
            freight_value=Decimal("2.00"),
        )
    ]
    products = [ProductRecord(product_id="PROD_NO_CAT", product_category_name=None)]
    sellers = [SellerRecord(seller_id="SELL_X")]

    repo = MockRepository(order, items, products, sellers)
    llm = MockLLMClient()
    agent = OrderProductAgent()

    handoff = await agent.investigate(case, repo, llm)

    assert handoff.category_count == 0
    assert handoff.category_names == []
    assert handoff.has_multiple_categories is False


@pytest.mark.asyncio
async def test_order_product_no_items():
    case = create_sample_case("ORD_NO_ITEMS")
    order = OrderRecord(order_id="ORD_NO_ITEMS", customer_id="CUST_5", order_status="unavailable")
    repo = MockRepository(order, items=[], products=[], sellers=[])
    llm = MockLLMClient()
    agent = OrderProductAgent()

    handoff = await agent.investigate(case, repo, llm)

    assert handoff.has_items is False
    assert handoff.item_count == 0
    assert handoff.seller_count == 0
    assert handoff.product_count == 0
    assert handoff.category_count == 0
    assert handoff.is_multi_item is False
    assert handoff.is_multi_seller is False
    assert handoff.has_multiple_categories is False
    assert handoff.item_ids == []
    assert handoff.seller_ids == []
    assert handoff.product_ids == []
    assert handoff.category_names == []


@pytest.mark.asyncio
async def test_order_product_array_caps():
    case = create_sample_case("ORD_CAPS")
    order = OrderRecord(order_id="ORD_CAPS", customer_id="CUST_6", order_status="delivered")

    items = []
    products = []
    sellers = []

    # 7 items, 4 sellers, 6 products, 6 categories
    for i in range(1, 8):
        sid = f"SELL_{min(i, 4)}"
        pid = f"PROD_{min(i, 6)}"
        cat = f"cat_{min(i, 6)}"

        items.append(
            ItemRecord(
                order_id="ORD_CAPS",
                order_item_id=i,
                product_id=pid,
                seller_id=sid,
                shipping_limit_date="2018-03-01 00:00:00",
                price=Decimal("10.00"),
                freight_value=Decimal("2.00"),
            )
        )
        products.append(ProductRecord(product_id=pid, product_category_name=cat))
        sellers.append(SellerRecord(seller_id=sid))

    repo = MockRepository(order, items, products, sellers)
    llm = MockLLMClient()
    agent = OrderProductAgent()

    handoff = await agent.investigate(case, repo, llm)

    # Full counts
    assert handoff.item_count == 7
    assert handoff.seller_count == 4
    assert handoff.product_count == 6
    assert handoff.category_count == 6

    # Capped presentation arrays (5 items, 3 sellers, 5 products, 5 categories)
    assert len(handoff.item_ids) == 5
    assert len(handoff.seller_ids) == 3
    assert len(handoff.product_ids) == 5
    assert len(handoff.category_names) == 5


@pytest.mark.asyncio
async def test_order_product_llm_fallback():
    case = create_sample_case("ORD_FALLBACK")
    order = OrderRecord(order_id="ORD_FALLBACK", customer_id="CUST_7", order_status="delivered")
    items = [
        ItemRecord(
            order_id="ORD_FALLBACK",
            order_item_id=1,
            product_id="PROD_X",
            seller_id="SELL_1",
            shipping_limit_date="2018-03-01 00:00:00",
            price=Decimal("20.00"),
            freight_value=Decimal("5.00"),
        )
    ]
    products = [ProductRecord(product_id="PROD_X", product_category_name="cama_mesa_banho")]
    sellers = [SellerRecord(seller_id="SELL_1")]

    repo = MockRepository(order, items, products, sellers)
    llm = MockLLMClient(should_fail=True)
    agent = OrderProductAgent()

    handoff = await agent.investigate(case, repo, llm)

    # Handled gracefully with fallback
    assert handoff.has_items is True
    assert handoff.item_count == 1
    assert any("LLM parse failed" in w for w in handoff.warnings)
