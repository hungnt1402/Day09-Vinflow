from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional, Set
from pydantic import BaseModel, ConfigDict

from vinflow.domain.agents import LLMClientProtocol
from vinflow.domain.case import CaseInput
from vinflow.domain.handoffs import DeliveryHandoff, SellerHandoffAnalysis
from vinflow.domain.repository import ItemRecord, RepositoryProtocol

DELIVERY_SYSTEM_PROMPT = """Bạn là Delivery Agent trong hệ thống multi-agent thương mại điện tử.
Nhiệm vụ của bạn là phân tích thời gian giao hàng, thời hạn bàn giao của seller và trách nhiệm giao trễ.

Quy tắc phân tích:
1. delivery_variance_hours = (delivered_at - estimated_delivery_at) theo số giờ, làm tròn 2 chữ số thập phân (ROUND_HALF_UP). Nếu thiếu mốc thời gian thì trả về null.
2. Với mỗi seller, tìm shipping_limit_date sớm nhất. handoff_variance_hours = (carrier_handoff_at - earliest_limit) theo số giờ, làm tròn 2 chữ số thập phân.
3. late_handoff = true nếu handoff_variance_hours > 0.
4. late_handoff_seller_ids bao gồm danh sách seller_id có late_handoff = true.
5. is_delivered_late = true nếu delivery_variance_hours > 0.
6. is_logistics_late = true nếu is_delivered_late = true và không có seller nào giao trễ (late_handoff_seller_ids rỗng).
"""


class DeliveryLLMResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    analysis_summary: str
    delivered_at: Optional[str] = None
    estimated_delivery_at: Optional[str] = None
    carrier_handoff_at: Optional[str] = None
    delivery_variance_hours: Optional[float] = None
    seller_handoff_analysis: List[SellerHandoffAnalysis]
    late_handoff_seller_ids: List[str]
    is_delivered_late: bool
    has_late_seller: bool
    is_logistics_late: bool


def parse_csv_datetime(dt_str: Optional[str]) -> Optional[datetime]:
    if not dt_str or not dt_str.strip():
        return None
    try:
        return datetime.strptime(dt_str.strip(), "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def calculate_variance_hours(dt1: Optional[datetime], dt2: Optional[datetime]) -> Optional[float]:
    """Calculate (dt1 - dt2) in hours, quantized to 2 decimal places using ROUND_HALF_UP."""
    if dt1 is None or dt2 is None:
        return None
    diff_seconds = (dt1 - dt2).total_seconds()
    hours_dec = Decimal(str(diff_seconds)) / Decimal("3600")
    quantized = hours_dec.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return float(quantized)


class DeliveryAgent:
    """Agent responsible for analyzing delivery timestamps and seller handoffs."""

    async def investigate(
        self,
        case: CaseInput,
        repository: RepositoryProtocol,
        llm: LLMClientProtocol,
    ) -> DeliveryHandoff:
        claimed_order_id = case.customer_request.claimed_order_id

        # 1. Retrieve facts from repository
        order = repository.get_order(claimed_order_id)
        raw_items = repository.get_items(claimed_order_id)

        warnings: List[str] = []
        source_refs: List[str] = []

        delivered_at: Optional[str] = None
        estimated_delivery_at: Optional[str] = None
        carrier_handoff_at: Optional[str] = None

        if order is not None:
            source_refs.append(f"orders:{claimed_order_id}")
            delivered_at = order.order_delivered_customer_date
            estimated_delivery_at = order.order_estimated_delivery_date
            carrier_handoff_at = order.order_delivered_carrier_date
        else:
            warnings.append(f"Order {claimed_order_id} not found in repository")

        # Parse timestamps
        dt_delivered = parse_csv_datetime(delivered_at)
        dt_estimated = parse_csv_datetime(estimated_delivery_at)
        dt_carrier = parse_csv_datetime(carrier_handoff_at)

        # 2. Compute delivery variance
        delivery_variance_hours = calculate_variance_hours(dt_delivered, dt_estimated)
        is_delivered_late = delivery_variance_hours is not None and delivery_variance_hours > 0

        # 3. Analyze seller handoffs
        seller_handoff_analysis: List[SellerHandoffAnalysis] = []
        late_handoff_seller_ids: List[str] = []

        if raw_items:
            # Sort items strictly by order_item_id
            items = sorted(raw_items, key=lambda x: x.order_item_id)
            source_refs.extend([f"order_items:{claimed_order_id}:{it.order_item_id}" for it in items])

            # Group items by seller and find earliest shipping limit for each seller
            seller_earliest_limit: Dict[str, str] = {}
            seller_order_of_appearance: List[str] = []
            seen_sellers: Set[str] = set()

            for it in items:
                sid = it.seller_id
                if sid not in seen_sellers:
                    seen_sellers.add(sid)
                    seller_order_of_appearance.append(sid)

                limit_str = it.shipping_limit_date
                if sid not in seller_earliest_limit:
                    seller_earliest_limit[sid] = limit_str
                else:
                    # Compare datetime to keep the earliest
                    dt_curr = parse_csv_datetime(limit_str)
                    dt_existing = parse_csv_datetime(seller_earliest_limit[sid])
                    if dt_curr and dt_existing and dt_curr < dt_existing:
                        seller_earliest_limit[sid] = limit_str

            for sid in seller_order_of_appearance:
                source_refs.append(f"sellers:{sid}")
                limit_str = seller_earliest_limit[sid]
                dt_limit = parse_csv_datetime(limit_str)

                handoff_var = calculate_variance_hours(dt_carrier, dt_limit)
                late_handoff = handoff_var is not None and handoff_var > 0

                if late_handoff:
                    late_handoff_seller_ids.append(sid)

                seller_handoff_analysis.append(
                    SellerHandoffAnalysis(
                        seller_id=sid,
                        shipping_limit_at=limit_str,
                        handoff_variance_hours=handoff_var,
                        late_handoff=late_handoff,
                    )
                )

        has_late_seller = len(late_handoff_seller_ids) > 0
        is_logistics_late = is_delivered_late and not has_late_seller

        # 4. Structured LLM Call
        payload = {
            "case_id": case.case_id,
            "claimed_order_id": claimed_order_id,
            "delivered_at": delivered_at,
            "estimated_delivery_at": estimated_delivery_at,
            "carrier_handoff_at": carrier_handoff_at,
            "canonical_facts": {
                "delivery_variance_hours": delivery_variance_hours,
                "is_delivered_late": is_delivered_late,
                "has_late_seller": has_late_seller,
                "is_logistics_late": is_logistics_late,
                "late_handoff_seller_ids": late_handoff_seller_ids,
            },
        }

        try:
            llm_response = await llm.parse(
                agent_name="DeliveryAgent",
                system_prompt=DELIVERY_SYSTEM_PROMPT,
                payload=payload,
                response_model=DeliveryLLMResponse,
            )
            _ = llm_response.analysis_summary
        except Exception as e:
            warnings.append(f"LLM parse failed, falling back to deterministic facts: {str(e)}")

        # 5. Return handoff with deterministic cross-check
        return DeliveryHandoff(
            case_id=case.case_id,
            claimed_order_id=claimed_order_id,
            delivered_at=delivered_at,
            estimated_delivery_at=estimated_delivery_at,
            carrier_handoff_at=carrier_handoff_at,
            delivery_variance_hours=delivery_variance_hours,
            seller_handoff_analysis=seller_handoff_analysis,
            late_handoff_seller_ids=late_handoff_seller_ids,
            is_delivered_late=is_delivered_late,
            has_late_seller=has_late_seller,
            is_logistics_late=is_logistics_late,
            source_refs=source_refs,
            warnings=warnings,
        )
