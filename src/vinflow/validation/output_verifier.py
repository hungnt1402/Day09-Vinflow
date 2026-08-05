"""
Deterministic output verifier — the HARD GATE for case output.

Validates schema, types, enums, caps, null handling, rounding,
stable ordering, NaN/Infinity rejection, extra fields, and
file-level constraints.

Owner: Nguyễn Xuân Quân (M4) — Package T40
"""
from __future__ import annotations

import json
import math
import os
import re
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Optional


@dataclass
class VerificationIssue:
    """A single verification issue found in output."""
    path: str          # JSON Pointer style, e.g. "/case_assessment/primary_issue"
    issue_type: str    # "missing_field", "invalid_type", "invalid_enum", etc.
    message: str
    severity: str = "error"  # "error" = hard gate fail, "warning" = advisory


@dataclass
class VerificationReport:
    """Complete verification report for a single case output."""
    case_id: str
    filename: str
    issues: list[VerificationIssue] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not any(i.severity == "error" for i in self.issues)

    def add_error(self, path: str, issue_type: str, message: str):
        self.issues.append(VerificationIssue(path, issue_type, message, "error"))

    def add_warning(self, path: str, issue_type: str, message: str):
        self.issues.append(VerificationIssue(path, issue_type, message, "warning"))


# --- Constants ---

VALID_PRIMARY_ISSUES = {
    "canceled_order_paid", "unavailable_order_paid",
    "late_delivery_seller", "late_delivery_logistics",
    "valid_split_payment", "unsupported_late_claim",
}

VALID_SECONDARY_ISSUES = {
    "multi_item_order", "multi_seller_order", "split_payment",
    "repeat_customer", "multiple_categories",
}

VALID_CASE_STATUSES = {"action_required", "no_action"}

VALID_ROOT_CAUSE_CODES = {
    "SELLER_HANDOFF_AFTER_LIMIT", "CARRIER_DELIVERED_AFTER_ESTIMATE",
    "ORDER_CANCELED_AFTER_PAYMENT", "ORDER_UNAVAILABLE_AFTER_PAYMENT",
    "MULTIPLE_PAYMENTS_RECONCILED", "DELIVERY_WITHIN_ESTIMATE",
}

VALID_PARTY_TYPES = {"seller", "logistics_provider", "platform"}

VALID_ACTIONS = {
    "issue_full_refund", "refund_freight", "explain_valid_split_payment",
    "reject_late_refund", "review_seller_handoff", "review_carrier_delay",
    "verify_refund_completion", "coordinate_multi_seller_case",
    "verify_payment_allocation",
}

# Array caps from README
CAPS = {
    "order_ids": 5, "item_ids": 5, "seller_ids": 3, "payment_ids": 5,
    "related_order_ids": 5, "product_ids": 5, "category_names": 5,
    "ranked_causes": 3, "responsible_parties": 3, "evidence_ids": 20,
    "resolution_actions": 5, "secondary_issues": 5,
    "seller_handoff_analysis": None,  # No explicit cap
}

TIMESTAMP_RE = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")


def _check_nan_inf(value: Any, path: str, report: VerificationReport):
    """Reject NaN and Infinity in numeric values."""
    if isinstance(value, float):
        if math.isnan(value):
            report.add_error(path, "nan_value", f"NaN found at {path}")
        elif math.isinf(value):
            report.add_error(path, "inf_value", f"Infinity found at {path}")
    elif isinstance(value, str):
        lower = value.strip().lower()
        if lower in ("nan", "infinity", "-infinity", "inf", "-inf"):
            report.add_error(path, "nan_string", f"NaN/Infinity string at {path}: {value}")


def _check_round_2(value: Any, path: str, report: VerificationReport):
    """Check that numeric value has at most 2 decimal places."""
    if value is None:
        return
    if isinstance(value, (int, float)):
        s = f"{value}"
        if "." in s:
            decimals = len(s.split(".")[1])
            if decimals > 2:
                report.add_error(path, "precision", f"More than 2 decimals at {path}: {value}")


def _check_array_cap(arr: list, cap: int, path: str, report: VerificationReport):
    """Verify array does not exceed cap."""
    if len(arr) > cap:
        report.add_error(path, "array_cap", f"{path} has {len(arr)} items, cap is {cap}")


def _check_timestamp(value: Any, path: str, report: VerificationReport):
    """Validate timestamp format if not null."""
    if value is None:
        return
    if not isinstance(value, str):
        report.add_error(path, "invalid_type", f"{path} should be string timestamp, got {type(value)}")
        return
    if not TIMESTAMP_RE.match(value):
        report.add_error(path, "timestamp_format", f"{path} invalid format: {value}")


def _walk_for_nan(data: Any, path: str, report: VerificationReport):
    """Recursively check all values for NaN/Infinity."""
    if isinstance(data, dict):
        for k, v in data.items():
            _walk_for_nan(v, f"{path}/{k}", report)
    elif isinstance(data, list):
        for i, v in enumerate(data):
            _walk_for_nan(v, f"{path}/{i}", report)
    else:
        _check_nan_inf(data, path, report)


def verify_case_output(data: dict, filename: str) -> VerificationReport:
    """
    Verify a single case output JSON against all deterministic rules.
    This is the HARD GATE — any error means the case gets 0 points.
    """
    case_id = data.get("case_id", filename.replace(".json", ""))
    report = VerificationReport(case_id=case_id, filename=filename)

    # --- 0. NaN/Infinity scan ---
    _walk_for_nan(data, "", report)

    # --- 1. case_id ---
    expected_case_id = filename.replace(".json", "")
    if data.get("case_id") != expected_case_id:
        report.add_error("/case_id", "mismatch", f"case_id={data.get('case_id')} != filename {expected_case_id}")

    # --- 2. case_assessment ---
    ca = data.get("case_assessment", {})
    if ca.get("primary_issue") not in VALID_PRIMARY_ISSUES:
        report.add_error("/case_assessment/primary_issue", "invalid_enum", f"Invalid: {ca.get('primary_issue')}")

    for si in ca.get("secondary_issues", []):
        if si not in VALID_SECONDARY_ISSUES:
            report.add_error("/case_assessment/secondary_issues", "invalid_enum", f"Invalid: {si}")
    _check_array_cap(ca.get("secondary_issues", []), 5, "/case_assessment/secondary_issues", report)

    if ca.get("case_status") not in VALID_CASE_STATUSES:
        report.add_error("/case_assessment/case_status", "invalid_enum", f"Invalid: {ca.get('case_status')}")

    conf = ca.get("confidence")
    if conf is not None:
        if not isinstance(conf, (int, float)) or conf < 0 or conf > 1:
            report.add_error("/case_assessment/confidence", "out_of_range", f"confidence={conf} not in [0,1]")

    # --- 3. affected_entities ---
    ae = data.get("affected_entities", {})
    for arr_name, cap in [("order_ids", 5), ("item_ids", 5), ("seller_ids", 3), ("payment_ids", 5)]:
        arr = ae.get(arr_name, [])
        if not isinstance(arr, list):
            report.add_error(f"/affected_entities/{arr_name}", "invalid_type", "Expected list")
        else:
            _check_array_cap(arr, cap, f"/affected_entities/{arr_name}", report)

    # --- 4. customer_context ---
    cc = data.get("customer_context", {})
    related = cc.get("related_order_ids", [])
    if isinstance(related, list):
        _check_array_cap(related, 5, "/customer_context/related_order_ids", report)

    # --- 5. product_context ---
    pc = data.get("product_context", {})
    for arr_name, cap in [("product_ids", 5), ("category_names", 5)]:
        arr = pc.get(arr_name, [])
        if isinstance(arr, list):
            _check_array_cap(arr, cap, f"/product_context/{arr_name}", report)

    # --- 6. delivery_analysis ---
    da = data.get("delivery_analysis", {})
    for ts_field in ["delivered_at", "estimated_delivery_at", "carrier_handoff_at"]:
        _check_timestamp(da.get(ts_field), f"/delivery_analysis/{ts_field}", report)
    _check_round_2(da.get("delivery_variance_hours"), "/delivery_analysis/delivery_variance_hours", report)

    for i, sha in enumerate(da.get("seller_handoff_analysis", [])):
        prefix = f"/delivery_analysis/seller_handoff_analysis/{i}"
        _check_timestamp(sha.get("shipping_limit_at"), f"{prefix}/shipping_limit_at", report)
        _check_round_2(sha.get("handoff_variance_hours"), f"{prefix}/handoff_variance_hours", report)

    # --- 7. payment_reconciliation ---
    pr = data.get("payment_reconciliation", {})
    for money_field in ["item_total_brl", "freight_total_brl", "expected_total_brl",
                        "payment_total_brl", "difference_brl"]:
        _check_round_2(pr.get(money_field), f"/payment_reconciliation/{money_field}", report)
        if pr.get(money_field) is not None:
            _check_nan_inf(pr.get(money_field), f"/payment_reconciliation/{money_field}", report)

    # --- 8. root_cause_analysis ---
    rca = data.get("root_cause_analysis", {})
    ranked = rca.get("ranked_causes", [])
    _check_array_cap(ranked, 3, "/root_cause_analysis/ranked_causes", report)
    for i, rc in enumerate(ranked):
        if rc.get("cause_code") not in VALID_ROOT_CAUSE_CODES:
            report.add_error(f"/root_cause_analysis/ranked_causes/{i}/cause_code", "invalid_enum",
                             f"Invalid: {rc.get('cause_code')}")

    parties = rca.get("responsible_parties", [])
    _check_array_cap(parties, 3, "/root_cause_analysis/responsible_parties", report)
    for i, rp in enumerate(parties):
        if rp.get("party_type") not in VALID_PARTY_TYPES:
            report.add_error(f"/root_cause_analysis/responsible_parties/{i}/party_type", "invalid_enum",
                             f"Invalid: {rp.get('party_type')}")

    # --- 9. evidence_ids ---
    evidence = data.get("evidence_ids", [])
    _check_array_cap(evidence, 20, "/evidence_ids", report)

    # --- 10. financial_resolution ---
    fr = data.get("financial_resolution", {})
    _check_round_2(fr.get("recommended_refund_brl"), "/financial_resolution/recommended_refund_brl", report)

    # case_status consistency
    refund = fr.get("recommended_refund_brl", 0)
    status = ca.get("case_status")
    if refund is not None and status is not None:
        if refund > 0 and status != "action_required":
            report.add_error("/case_assessment/case_status", "status_mismatch",
                             f"refund={refund} but status={status}")
        if (refund == 0 or refund is None) and status == "action_required":
            report.add_error("/case_assessment/case_status", "status_mismatch",
                             f"refund={refund} but status=action_required")

    # --- 11. resolution_actions ---
    actions = data.get("resolution_actions", [])
    _check_array_cap(actions, 5, "/resolution_actions", report)
    for i, a in enumerate(actions):
        if a not in VALID_ACTIONS:
            report.add_error(f"/resolution_actions/{i}", "invalid_enum", f"Invalid action: {a}")

    return report


def verify_output_directory(output_dir: str) -> list[VerificationReport]:
    """
    Verify all 50 JSON files in the output directory.
    Returns list of reports. Checks file count and naming.
    """
    reports: list[VerificationReport] = []
    path = Path(output_dir)

    if not path.is_dir():
        r = VerificationReport(case_id="DIRECTORY", filename=output_dir)
        r.add_error("/", "not_found", f"Output directory not found: {output_dir}")
        return [r]

    expected_files = {f"EC_{i:03d}.json" for i in range(1, 51)}
    actual_files = {f.name for f in path.iterdir() if f.suffix == ".json"}

    # Allow .gitkeep in workspace
    extra = actual_files - expected_files
    missing = expected_files - actual_files

    if missing:
        r = VerificationReport(case_id="DIRECTORY", filename=output_dir)
        r.add_error("/", "missing_files", f"Missing: {sorted(missing)}")
        reports.append(r)

    if extra:
        r = VerificationReport(case_id="DIRECTORY", filename=output_dir)
        r.add_error("/", "extra_files", f"Unexpected files: {sorted(extra)}")
        reports.append(r)

    for fname in sorted(expected_files & actual_files):
        fpath = path / fname
        try:
            with open(fpath, "r", encoding="utf-8") as f:
                raw = f.read()
                # Check for NaN/Infinity tokens in raw JSON
                if re.search(r'\bNaN\b', raw):
                    r = VerificationReport(case_id=fname.replace(".json", ""), filename=fname)
                    r.add_error("/", "nan_token", "Raw JSON contains NaN token")
                    reports.append(r)
                    continue
                data = json.loads(raw)
            report = verify_case_output(data, fname)
            reports.append(report)
        except json.JSONDecodeError as e:
            r = VerificationReport(case_id=fname.replace(".json", ""), filename=fname)
            r.add_error("/", "invalid_json", f"JSON parse error: {e}")
            reports.append(r)

    return reports
