"""Tests for OlistRepository."""

import pytest
from vinflow.config import DATA_DIR
from vinflow.data.olist_repository import OlistRepository


@pytest.fixture(scope="module")
def repository():
    if not DATA_DIR.exists():
        pytest.skip("DATA_DIR does not exist")
    return OlistRepository(DATA_DIR)


def test_repository_lookup(repository):
    # Test lookup of known case order EC_001 order_id: e5f704ae1578e0c90060938ff5d564ef (or sample query)
    order = repository.get_order("e5f704ae1578e0c90060938ff5d564ef")
    if order:
        assert order.order_id == "e5f704ae1578e0c90060938ff5d564ef"
        customer = repository.get_customer(order.customer_id)
        assert customer is not None
        orders = repository.get_customer_orders(customer.customer_unique_id)
        assert len(orders) >= 1

def test_evidence_exists(repository):
    # Valid evidence tests
    assert repository.evidence_exists("policy:SELLER_HANDOFF_AFTER_LIMIT")
    assert repository.evidence_exists("policy:ORDER_CANCELED_AFTER_PAYMENT")
    assert not repository.evidence_exists("policy:INVALID_CAUSE")
    assert not repository.evidence_exists("random_string")
