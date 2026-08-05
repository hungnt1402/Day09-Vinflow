"""Tests for PaymentAgent."""

import asyncio
from decimal import Decimal
import pytest
from vinflow.agents.payment_agent import PaymentAgent
from vinflow.config import DATA_DIR, INPUT_DIR
from vinflow.data.olist_repository import OlistRepository
from vinflow.domain.case import CaseInput, CustomerRequest, InvestigationScope
from vinflow.domain.repository import ItemRecord, PaymentRecord
from vinflow.io.input_reader import InputReader


@pytest.fixture(scope="module")
def setup_data():
    if not DATA_DIR.exists() or not (INPUT_DIR / "input.zip").exists():
        pytest.skip("Dataset or input zip missing")
    repo = OlistRepository(DATA_DIR)
    cases = InputReader.read_inputs(INPUT_DIR / "input.zip")
    return repo, cases


def test_payment_agent_cases(setup_data):
    repo, cases = setup_data
    agent = PaymentAgent()

    async def run():
        split_payment_count = 0
        for case in cases:
            handoff = await agent.investigate(case, repo)
            assert handoff.case_id == case.case_id
            assert handoff.claimed_order_id == case.customer_request.claimed_order_id

            if len(handoff.payment_ids) >= 2:
                split_payment_count += 1

        # Real result validation per PLAN.md acceptance: 13 split payment cases
        assert split_payment_count == 13

    asyncio.run(run())


def test_payment_tolerance_boundary():
    class DummyRepo:
        def get_items(self, order_id: str):
            return [
                ItemRecord(
                    order_id=order_id,
                    order_item_id=1,
                    product_id="p1",
                    seller_id="s1",
                    shipping_limit_date="2018-01-01 00:00:00",
                    price=Decimal("100.00"),
                    freight_value=Decimal("10.00"),
                )
            ]

        def get_payments(self, order_id: str):
            # Difference = 0.10 BRL -> Reconciled True
            return [
                PaymentRecord(
                    order_id=order_id,
                    payment_sequential=1,
                    payment_type="credit_card",
                    payment_installments=1,
                    payment_value=Decimal("110.10"),
                )
            ]

    agent = PaymentAgent()
    case = CaseInput(
        case_id="EC_DUMMY",
        customer_request=CustomerRequest(language="vi", message="test", claimed_order_id="ord1"),
        investigation_scope=InvestigationScope(),
    )

    async def run():
        handoff = await agent.investigate(case, DummyRepo())
        assert handoff.difference_brl == Decimal("0.10")
        assert handoff.reconciled is True

        class DummyRepo2(DummyRepo):
            def get_payments(self, order_id: str):
                return [
                    PaymentRecord(
                        order_id=order_id,
                        payment_sequential=1,
                        payment_type="credit_card",
                        payment_installments=1,
                        payment_value=Decimal("110.11"),
                    )
                ]

        handoff2 = await agent.investigate(case, DummyRepo2())
        assert handoff2.difference_brl == Decimal("0.11")
        assert handoff2.reconciled is False

    asyncio.run(run())


def test_payment_no_item_contract():
    class NoItemRepo:
        def get_items(self, order_id: str):
            return []

        def get_payments(self, order_id: str):
            return [
                PaymentRecord(
                    order_id=order_id,
                    payment_sequential=1,
                    payment_type="boleto",
                    payment_installments=1,
                    payment_value=Decimal("50.00"),
                )
            ]

    agent = PaymentAgent()
    case = CaseInput(
        case_id="EC_NO_ITEM",
        customer_request=CustomerRequest(language="vi", message="test", claimed_order_id="ord_no_item"),
        investigation_scope=InvestigationScope(),
    )

    async def run():
        handoff = await agent.investigate(case, NoItemRepo())
        assert handoff.payment_total_brl == Decimal("50.00")
        assert handoff.item_total_brl == Decimal("0.00")
        assert handoff.freight_total_brl == Decimal("0.00")
        assert handoff.expected_total_brl is None
        assert handoff.difference_brl is None
        assert handoff.reconciled is None

    asyncio.run(run())
