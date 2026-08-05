"""Handoff data models passed between domain agents."""

from decimal import Decimal
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field


class CustomerHandoff(BaseModel):
    """Handoff output produced by CustomerAgent."""
    model_config = ConfigDict(extra="forbid")

    case_id: str
    claimed_order_id: str
    customer_unique_id: str
    is_repeat_customer: bool
    related_order_ids: List[str] = Field(default_factory=list)
    source_refs: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class PaymentHandoff(BaseModel):
    """Handoff output produced by PaymentAgent."""
    model_config = ConfigDict(extra="forbid")

    case_id: str
    claimed_order_id: str
    currency: str = "BRL"
    item_total_brl: Optional[Decimal] = None
    freight_total_brl: Optional[Decimal] = None
    expected_total_brl: Optional[Decimal] = None
    payment_total_brl: Decimal
    difference_brl: Optional[Decimal] = None
    reconciled: Optional[bool] = None
    payment_types: List[str] = Field(default_factory=list)
    payment_ids: List[str] = Field(default_factory=list)
    source_refs: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class OrderProductHandoff(BaseModel):
    """Handoff output produced by OrderProductAgent."""
    model_config = ConfigDict(extra="forbid")

    case_id: str
    claimed_order_id: str
    order_status: str
    has_items: bool
    item_ids: List[str] = Field(default_factory=list)
    seller_ids: List[str] = Field(default_factory=list)
    product_ids: List[str] = Field(default_factory=list)
    category_names: List[str] = Field(default_factory=list)
    is_multi_item: bool = False
    is_multi_seller: bool = False
    has_multiple_categories: bool = False
    source_refs: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class DeliveryHandoff(BaseModel):
    """Handoff output produced by DeliveryAgent."""
    model_config = ConfigDict(extra="forbid")

    case_id: str
    claimed_order_id: str
    delivered_at: Optional[str] = None
    estimated_delivery_at: Optional[str] = None
    carrier_handoff_at: Optional[str] = None
    delivery_variance_hours: Optional[float] = None
    seller_handoff_analysis: List[dict] = Field(default_factory=list)
    late_handoff_seller_ids: List[str] = Field(default_factory=list)
    is_late_delivery_seller: bool = False
    is_late_delivery_logistics: bool = False
    source_refs: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
