from typing import List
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
