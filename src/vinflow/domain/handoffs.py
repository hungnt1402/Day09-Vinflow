from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field


class OrderProductHandoff(BaseModel):
    model_config = ConfigDict(extra="forbid")
    case_id: str
    claimed_order_id: str
    item_ids: List[str]
    seller_ids: List[str]
    product_ids: List[str]
    category_names: List[str]
    has_items: bool
    item_count: int
    seller_count: int
    product_count: int
    category_count: int
    is_multi_item: bool
    is_multi_seller: bool
    has_multiple_categories: bool
    source_refs: List[str]
    warnings: List[str] = Field(default_factory=list)


class SellerHandoffAnalysis(BaseModel):
    model_config = ConfigDict(extra="forbid")
    seller_id: str
    shipping_limit_at: str
    handoff_variance_hours: Optional[float] = None
    late_handoff: bool


class DeliveryHandoff(BaseModel):
    model_config = ConfigDict(extra="forbid")
    case_id: str
    claimed_order_id: str
    delivered_at: Optional[str] = None
    estimated_delivery_at: Optional[str] = None
    carrier_handoff_at: Optional[str] = None
    delivery_variance_hours: Optional[float] = None
    seller_handoff_analysis: List[SellerHandoffAnalysis]
    late_handoff_seller_ids: List[str]
    is_delivered_late: bool
    has_late_seller: bool
    is_logistics_late: bool
    source_refs: List[str]
    warnings: List[str] = Field(default_factory=list)
