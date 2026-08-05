"""
Evidence ID verifier — validates format and existence in CSV data.

Evidence ID format (5 valid patterns only):
  order:<order_id>
  item:<order_id>:<order_item_id>
  payment:<order_id>:<payment_sequential>
  seller:<seller_id>
  policy:<root_cause_code>

Owner: Nguyễn Xuân Quân (M4) — Package T40
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from vinflow.policy.ec_policy_v2 import RootCauseCode


# All valid root cause codes
VALID_ROOT_CAUSE_CODES = {e.value for e in RootCauseCode}

# Regex patterns for each evidence type
EVIDENCE_PATTERNS = {
    "order": re.compile(r"^order:(.+)$"),
    "item": re.compile(r"^item:(.+):(\d+)$"),
    "payment": re.compile(r"^payment:(.+):(\d+)$"),
    "seller": re.compile(r"^seller:(.+)$"),
    "policy": re.compile(r"^policy:(.+)$"),
}


@dataclass
class EvidenceIssue:
    """A single evidence validation issue."""
    evidence_id: str
    issue_type: str   # "invalid_format", "not_found", "wrong_case", "invalid_policy"
    message: str


@dataclass
class EvidenceVerificationResult:
    """Result of evidence verification for a single case."""
    case_id: str
    total_evidence: int
    valid_count: int
    invalid_count: int
    issues: list[EvidenceIssue] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.invalid_count == 0


def parse_evidence_id(evidence_id: str) -> Optional[tuple[str, dict]]:
    """
    Parse an evidence ID string into (type, components).
    Returns None if format is invalid.
    """
    for etype, pattern in EVIDENCE_PATTERNS.items():
        m = pattern.match(evidence_id)
        if m:
            groups = m.groups()
            if etype == "order":
                return (etype, {"order_id": groups[0]})
            elif etype == "item":
                return (etype, {"order_id": groups[0], "order_item_id": int(groups[1])})
            elif etype == "payment":
                return (etype, {"order_id": groups[0], "payment_sequential": int(groups[1])})
            elif etype == "seller":
                return (etype, {"seller_id": groups[0]})
            elif etype == "policy":
                return (etype, {"root_cause_code": groups[0]})
    return None


def verify_evidence_ids(
    case_id: str,
    claimed_order_id: str,
    evidence_ids: list[str],
    existing_order_ids: set[str],
    existing_item_keys: set[tuple[str, int]],      # (order_id, order_item_id)
    existing_payment_keys: set[tuple[str, int]],    # (order_id, payment_sequential)
    existing_seller_ids: set[str],
) -> EvidenceVerificationResult:
    """
    Verify all evidence IDs for a case.

    Args:
        case_id: The case identifier
        claimed_order_id: The order being investigated
        evidence_ids: List of evidence ID strings to verify
        existing_order_ids: Set of valid order IDs from CSV
        existing_item_keys: Set of (order_id, item_id) tuples from CSV
        existing_payment_keys: Set of (order_id, seq) tuples from CSV
        existing_seller_ids: Set of valid seller IDs from CSV

    Returns:
        EvidenceVerificationResult with all issues found
    """
    issues: list[EvidenceIssue] = []
    valid = 0

    for eid in evidence_ids:
        parsed = parse_evidence_id(eid)

        if parsed is None:
            issues.append(EvidenceIssue(
                evidence_id=eid,
                issue_type="invalid_format",
                message=f"Evidence ID does not match any valid pattern: {eid}",
            ))
            continue

        etype, components = parsed

        if etype == "order":
            oid = components["order_id"]
            if oid not in existing_order_ids:
                issues.append(EvidenceIssue(eid, "not_found", f"Order {oid} not in CSV"))
                continue
            if oid != claimed_order_id:
                issues.append(EvidenceIssue(eid, "wrong_case", f"Order {oid} != claimed {claimed_order_id}"))
                continue

        elif etype == "item":
            key = (components["order_id"], components["order_item_id"])
            if key not in existing_item_keys:
                issues.append(EvidenceIssue(eid, "not_found", f"Item {key} not in CSV"))
                continue
            if components["order_id"] != claimed_order_id:
                issues.append(EvidenceIssue(eid, "wrong_case", f"Item order {components['order_id']} != claimed"))
                continue

        elif etype == "payment":
            key = (components["order_id"], components["payment_sequential"])
            if key not in existing_payment_keys:
                issues.append(EvidenceIssue(eid, "not_found", f"Payment {key} not in CSV"))
                continue
            if components["order_id"] != claimed_order_id:
                issues.append(EvidenceIssue(eid, "wrong_case", f"Payment order != claimed"))
                continue

        elif etype == "seller":
            sid = components["seller_id"]
            if sid not in existing_seller_ids:
                issues.append(EvidenceIssue(eid, "not_found", f"Seller {sid} not in CSV"))
                continue

        elif etype == "policy":
            code = components["root_cause_code"]
            if code not in VALID_ROOT_CAUSE_CODES:
                issues.append(EvidenceIssue(eid, "invalid_policy", f"Unknown root cause: {code}"))
                continue

        valid += 1

    return EvidenceVerificationResult(
        case_id=case_id,
        total_evidence=len(evidence_ids),
        valid_count=valid,
        invalid_count=len(issues),
        issues=issues,
    )
