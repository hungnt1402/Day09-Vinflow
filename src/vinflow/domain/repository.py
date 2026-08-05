"""Repository record models and interface protocol."""

from decimal import Decimal
from typing import List, Optional, Protocol
from pydantic import BaseModel, ConfigDict, Field


class OrderRecord(BaseModel):
    """Order record from orders dataset."""
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    order_id: str
    customer_id: str
    order_status: str
    order_purchase_timestamp: str
    order_approved_at: Optional[str] = None
    order_delivered_carrier_date: Optional[str] = None
    order_delivered_customer_date: Optional[str] = None
    order_estimated_delivery_date: str
    source_row: int = Field(0, alias="_source_row")

    @property
    def _source_row(self) -> int:
        return self.source_row


class ItemRecord(BaseModel):
    """Item record from order items dataset."""
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    order_id: str
    order_item_id: int
    product_id: str
    seller_id: str
    shipping_limit_date: str
    price: Decimal
    freight_value: Decimal
    source_row: int = Field(0, alias="_source_row")

    @property
    def _source_row(self) -> int:
        return self.source_row


class PaymentRecord(BaseModel):
    """Payment record from order payments dataset."""
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    order_id: str
    payment_sequential: int
    payment_type: str
    payment_installments: int
    payment_value: Decimal
    source_row: int = Field(0, alias="_source_row")

    @property
    def _source_row(self) -> int:
        return self.source_row


class CustomerRecord(BaseModel):
    """Customer record from customers dataset."""
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    customer_id: str
    customer_unique_id: str
    customer_zip_code_prefix: str
    customer_city: str
    customer_state: str
    source_row: int = Field(0, alias="_source_row")

    @property
    def _source_row(self) -> int:
        return self.source_row


class ProductRecord(BaseModel):
    """Product record from products dataset."""
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    product_id: str
    product_category_name: Optional[str] = None
    product_name_lenght: Optional[float] = None
    product_description_lenght: Optional[float] = None
    product_photos_qty: Optional[float] = None
    product_weight_g: Optional[float] = None
    product_length_cm: Optional[float] = None
    product_height_cm: Optional[float] = None
    product_width_cm: Optional[float] = None
    source_row: int = Field(0, alias="_source_row")

    @property
    def _source_row(self) -> int:
        return self.source_row


class SellerRecord(BaseModel):
    """Seller record from sellers dataset."""
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    seller_id: str
    seller_zip_code_prefix: str
    seller_city: str
    seller_state: str
    source_row: int = Field(0, alias="_source_row")

    @property
    def _source_row(self) -> int:
        return self.source_row


class RepositoryProtocol(Protocol):
    """Protocol for data repository access."""

    def get_order(self, order_id: str) -> Optional[OrderRecord]:
        ...

    def get_items(self, order_id: str) -> List[ItemRecord]:
        ...

    def get_payments(self, order_id: str) -> List[PaymentRecord]:
        ...

    def get_customer(self, customer_id: str) -> Optional[CustomerRecord]:
        ...

    def get_customer_orders(self, customer_unique_id: str) -> List[OrderRecord]:
        ...

    def get_products(self, product_ids: List[str]) -> List[ProductRecord]:
        ...

    def get_sellers(self, seller_ids: List[str]) -> List[SellerRecord]:
        ...

    def evidence_exists(self, evidence_id: str) -> bool:
        ...
