"""Tests for InputReader."""

import pytest
from pathlib import Path
from vinflow.config import INPUT_DIR
from vinflow.io.input_reader import InputReader


def test_read_inputs_from_zip():
    zip_path = INPUT_DIR / "input.zip"
    if not zip_path.exists():
        pytest.skip("input.zip does not exist")

    cases = InputReader.read_inputs(zip_path)
    assert len(cases) == 50
    assert cases[0].case_id == "EC_001"
    assert cases[-1].case_id == "EC_050"
    
    # Verify unique claimed_order_id across 50 cases
    order_ids = [c.customer_request.claimed_order_id for c in cases]
    assert len(set(order_ids)) == 50


def test_invalid_source_path():
    with pytest.raises(FileNotFoundError):
        InputReader.read_inputs("non_existent_path.zip")
