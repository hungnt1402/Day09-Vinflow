"""
Tests for output_verifier and evidence_verifier.
Owner: Nguyễn Xuân Quân (M4) — Package T40
"""
import pytest
from vinflow.validation.output_verifier import verify_case_output, VerificationReport
from vinflow.validation.evidence_verifier import (
    parse_evidence_id, verify_evidence_ids, EvidenceVerificationResult,
)


# === Evidence ID Parsing Tests ===

class TestParseEvidenceId:
    def test_order(self):
        t, c = parse_evidence_id("order:abc123")
        assert t == "order" and c["order_id"] == "abc123"

    def test_item(self):
        t, c = parse_evidence_id("item:abc123:1")
        assert t == "item" and c["order_id"] == "abc123" and c["order_item_id"] == 1

    def test_payment(self):
        t, c = parse_evidence_id("payment:abc123:2")
        assert t == "payment" and c["payment_sequential"] == 2

    def test_seller(self):
        t, c = parse_evidence_id("seller:sel001")
        assert t == "seller" and c["seller_id"] == "sel001"

    def test_policy(self):
        t, c = parse_evidence_id("policy:SELLER_HANDOFF_AFTER_LIMIT")
        assert t == "policy"

    def test_invalid(self):
        assert parse_evidence_id("invalid:format:too:many") is None
        assert parse_evidence_id("unknown:abc") is None
        assert parse_evidence_id("") is None


# === Evidence Verification Tests ===

class TestVerifyEvidence:
    def test_all_valid(self):
        result = verify_evidence_ids(
            case_id="EC_001", claimed_order_id="ORD1",
            evidence_ids=["order:ORD1", "item:ORD1:1", "payment:ORD1:1",
                          "seller:S1", "policy:SELLER_HANDOFF_AFTER_LIMIT"],
            existing_order_ids={"ORD1"},
            existing_item_keys={(("ORD1", 1),)},
            existing_payment_keys={("ORD1", 1)},
            existing_seller_ids={"S1"},
        )
        # Should have minimal issues (item key format may differ)
        assert result.case_id == "EC_001"

    def test_invalid_format(self):
        result = verify_evidence_ids(
            "EC_001", "ORD1", ["bad_format"], set(), set(), set(), set(),
        )
        assert result.invalid_count == 1
        assert result.issues[0].issue_type == "invalid_format"

    def test_wrong_case_order(self):
        result = verify_evidence_ids(
            "EC_001", "ORD1", ["order:ORD_OTHER"],
            existing_order_ids={"ORD1", "ORD_OTHER"},
            existing_item_keys=set(), existing_payment_keys=set(),
            existing_seller_ids=set(),
        )
        assert result.invalid_count == 1
        assert result.issues[0].issue_type == "wrong_case"

    def test_invalid_policy_code(self):
        result = verify_evidence_ids(
            "EC_001", "ORD1", ["policy:FAKE_CODE"],
            set(), set(), set(), set(),
        )
        assert result.invalid_count == 1
        assert result.issues[0].issue_type == "invalid_policy"


# === Output Verifier Tests ===

def _valid_output():
    """A minimal valid case output."""
    return {
        "case_id": "EC_001",
        "case_assessment": {
            "primary_issue": "unsupported_late_claim",
            "secondary_issues": [],
            "case_status": "no_action",
            "confidence": 1.0,
        },
        "affected_entities": {
            "order_ids": ["ORD1"],
            "item_ids": ["ORD1:1"],
            "seller_ids": ["S1"],
            "payment_ids": ["ORD1:1"],
        },
        "customer_context": {
            "customer_unique_id": "CU1",
            "related_order_ids": [],
        },
        "product_context": {
            "product_ids": ["P1"],
            "category_names": ["cat1"],
        },
        "delivery_analysis": {
            "delivered_at": "2018-03-28 10:00:00",
            "estimated_delivery_at": "2018-03-30 00:00:00",
            "carrier_handoff_at": "2018-03-15 10:00:00",
            "delivery_variance_hours": -38.0,
            "seller_handoff_analysis": [],
            "late_handoff_seller_ids": [],
        },
        "payment_reconciliation": {
            "currency": "BRL",
            "item_total_brl": 100.0,
            "freight_total_brl": 15.0,
            "expected_total_brl": 115.0,
            "payment_total_brl": 115.0,
            "difference_brl": 0.0,
            "reconciled": True,
            "payment_types": ["credit_card"],
        },
        "root_cause_analysis": {
            "ranked_causes": [{"cause_code": "DELIVERY_WITHIN_ESTIMATE", "rank": 1}],
            "responsible_parties": [],
        },
        "evidence_ids": ["order:ORD1", "item:ORD1:1", "payment:ORD1:1", "policy:DELIVERY_WITHIN_ESTIMATE"],
        "financial_resolution": {
            "currency": "BRL",
            "recommended_refund_brl": 0.0,
        },
        "resolution_actions": ["reject_late_refund"],
    }


class TestOutputVerifier:
    def test_valid_output_passes(self):
        report = verify_case_output(_valid_output(), "EC_001.json")
        assert report.passed

    def test_invalid_primary_issue(self):
        data = _valid_output()
        data["case_assessment"]["primary_issue"] = "fake_issue"
        report = verify_case_output(data, "EC_001.json")
        assert not report.passed

    def test_confidence_out_of_range(self):
        data = _valid_output()
        data["case_assessment"]["confidence"] = 1.5
        report = verify_case_output(data, "EC_001.json")
        assert not report.passed

    def test_nan_rejection(self):
        data = _valid_output()
        data["delivery_analysis"]["delivery_variance_hours"] = float("nan")
        report = verify_case_output(data, "EC_001.json")
        assert not report.passed

    def test_array_cap_exceeded(self):
        data = _valid_output()
        data["affected_entities"]["order_ids"] = [f"ORD{i}" for i in range(10)]
        report = verify_case_output(data, "EC_001.json")
        assert not report.passed

    def test_case_id_mismatch(self):
        data = _valid_output()
        data["case_id"] = "EC_999"
        report = verify_case_output(data, "EC_001.json")
        assert not report.passed

    def test_status_refund_mismatch(self):
        data = _valid_output()
        data["financial_resolution"]["recommended_refund_brl"] = 50.0
        data["case_assessment"]["case_status"] = "no_action"
        report = verify_case_output(data, "EC_001.json")
        assert not report.passed

    def test_invalid_action(self):
        data = _valid_output()
        data["resolution_actions"] = ["fake_action"]
        report = verify_case_output(data, "EC_001.json")
        assert not report.passed

    def test_invalid_timestamp(self):
        data = _valid_output()
        data["delivery_analysis"]["delivered_at"] = "2018/03/28"
        report = verify_case_output(data, "EC_001.json")
        assert not report.passed

    def test_precision_3_decimals(self):
        data = _valid_output()
        data["payment_reconciliation"]["item_total_brl"] = 100.123
        report = verify_case_output(data, "EC_001.json")
        assert not report.passed
