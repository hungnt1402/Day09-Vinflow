"""
Verifier Agent — LLM semantic review + deterministic hard gate.

The Verifier Agent has two layers:
1. LLM semantic review (advisory only — can flag concerns but cannot pass/fail)
2. Deterministic verifier (HARD GATE — schema, math, evidence, caps, nulls)

Only the deterministic verifier can pass or fail a candidate output.

Owner: Nguyễn Xuân Quân (M4) — Package T40
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional, Protocol

from vinflow.validation.output_verifier import (
    verify_case_output, VerificationReport, VerificationIssue,
)
from vinflow.validation.evidence_verifier import (
    verify_evidence_ids, EvidenceVerificationResult,
)


# ---------------------------------------------------------------------------
# Protocols (will be replaced by T00 contracts)
# ---------------------------------------------------------------------------

class LLMClientProtocol(Protocol):
    async def parse(self, agent_name: str, system_prompt: str,
                    payload: dict, response_model: type) -> Any: ...


class RepositoryProtocol(Protocol):
    """Minimal repository interface for evidence verification."""
    def evidence_exists(self, evidence_id: str) -> bool: ...


class TraceWriterProtocol(Protocol):
    async def emit(self, event: dict) -> None: ...


# ---------------------------------------------------------------------------
# System Prompt for LLM Semantic Review
# ---------------------------------------------------------------------------

VERIFIER_SYSTEM_PROMPT = """You are the Verifier Agent in a multi-agent e-commerce dispute resolution system.

Review the candidate case output for semantic consistency:
1. Does the primary_issue match the order status and delivery data?
2. Are the secondary_issues complete and in correct order?
3. Is the refund amount correct for the primary issue type?
4. Are the resolution_actions in the correct order and complete?
5. Do the evidence_ids reference real entities from this case?
6. Is the case_status consistent with the refund amount?

Report any concerns as structured findings. Your review is ADVISORY only —
the deterministic verifier makes the final pass/fail decision.

Respond with a list of findings, each with: field_path, concern, severity (info/warning/error)."""


# ---------------------------------------------------------------------------
# Verifier Agent
# ---------------------------------------------------------------------------

@dataclass
class VerifierFinding:
    """A single finding from LLM semantic review."""
    field_path: str
    concern: str
    severity: str  # "info", "warning", "error"


@dataclass
class VerifierAgentResult:
    """Complete verification result combining LLM review + deterministic gate."""
    case_id: str
    deterministic_passed: bool
    deterministic_report: VerificationReport
    llm_findings: list[VerifierFinding] = field(default_factory=list)
    evidence_result: Optional[EvidenceVerificationResult] = None

    @property
    def passed(self) -> bool:
        """Only deterministic gate matters for pass/fail."""
        return self.deterministic_passed


class VerifierAgent:
    """
    Verifier Agent implementation.

    Signature (matches T00 contract):
        VerifierAgent.verify(case, candidate, repository, llm) -> VerificationReport
    """

    async def verify(
        self,
        case_id: str,
        candidate: dict,
        filename: str,
        claimed_order_id: str,
        existing_order_ids: set[str],
        existing_item_keys: set[tuple[str, int]],
        existing_payment_keys: set[tuple[str, int]],
        existing_seller_ids: set[str],
        llm: Optional[LLMClientProtocol] = None,
        trace_writer: Optional[TraceWriterProtocol] = None,
    ) -> VerifierAgentResult:
        """
        Verify a candidate case output.

        1. Run deterministic output verifier (hard gate)
        2. Run evidence verifier
        3. Optionally run LLM semantic review (advisory)
        4. Return combined result
        """
        # Step 1: Deterministic output verification (HARD GATE)
        det_report = verify_case_output(candidate, filename)

        # Step 2: Evidence verification
        evidence_ids = candidate.get("evidence_ids", [])
        ev_result = verify_evidence_ids(
            case_id=case_id,
            claimed_order_id=claimed_order_id,
            evidence_ids=evidence_ids,
            existing_order_ids=existing_order_ids,
            existing_item_keys=existing_item_keys,
            existing_payment_keys=existing_payment_keys,
            existing_seller_ids=existing_seller_ids,
        )

        # Merge evidence issues into deterministic report
        for ev_issue in ev_result.issues:
            det_report.add_error(
                f"/evidence_ids",
                f"evidence_{ev_issue.issue_type}",
                ev_issue.message,
            )

        # Step 3: LLM semantic review (advisory, optional)
        llm_findings: list[VerifierFinding] = []
        if llm is not None:
            try:
                llm_response = await llm.parse(
                    agent_name="verifier_agent",
                    system_prompt=VERIFIER_SYSTEM_PROMPT,
                    payload={"case_id": case_id, "candidate": candidate},
                    response_model=list,
                )
                if isinstance(llm_response, list):
                    for item in llm_response:
                        if isinstance(item, dict):
                            llm_findings.append(VerifierFinding(
                                field_path=item.get("field_path", "unknown"),
                                concern=item.get("concern", ""),
                                severity=item.get("severity", "info"),
                            ))
            except Exception:
                # LLM failure is non-fatal for verifier
                if trace_writer:
                    await trace_writer.emit({
                        "case_id": case_id,
                        "agent": "verifier_agent",
                        "event_type": "llm_review_failed",
                    })

        # Step 4: Emit trace
        if trace_writer:
            await trace_writer.emit({
                "case_id": case_id,
                "agent": "verifier_agent",
                "event_type": "verification_passed" if det_report.passed else "verification_failed",
                "error_count": len([i for i in det_report.issues if i.severity == "error"]),
                "llm_finding_count": len(llm_findings),
            })

        return VerifierAgentResult(
            case_id=case_id,
            deterministic_passed=det_report.passed,
            deterministic_report=det_report,
            llm_findings=llm_findings,
            evidence_result=ev_result,
        )
