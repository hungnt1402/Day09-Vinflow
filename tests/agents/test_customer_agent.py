"""Tests for CustomerAgent."""

import asyncio
import pytest
from vinflow.agents.customer_agent import CustomerAgent
from vinflow.config import DATA_DIR, INPUT_DIR
from vinflow.data.olist_repository import OlistRepository
from vinflow.io.input_reader import InputReader


@pytest.fixture(scope="module")
def setup_data():
    if not DATA_DIR.exists() or not (INPUT_DIR / "input.zip").exists():
        pytest.skip("Dataset or input zip missing")
    repo = OlistRepository(DATA_DIR)
    cases = InputReader.read_inputs(INPUT_DIR / "input.zip")
    return repo, cases


def test_customer_agent_cases(setup_data):
    repo, cases = setup_data
    agent = CustomerAgent()

    async def run():
        repeat_count = 0
        for case in cases:
            handoff = await agent.investigate(case, repo)
            assert handoff.case_id == case.case_id
            assert handoff.claimed_order_id == case.customer_request.claimed_order_id
            assert case.customer_request.claimed_order_id not in handoff.related_order_ids
            assert len(handoff.related_order_ids) <= 5

            if handoff.is_repeat_customer:
                repeat_count += 1

        # Real result validation per PLAN.md acceptance: 26/50 repeat customer cases
        assert repeat_count == 26

    asyncio.run(run())
