from decimal import Decimal
from typing import List, Optional, Protocol
from pydantic import BaseModel, ConfigDict


class OrderRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_id: str
    customer_id: str
    order_status: str
    order_purchase_timestamp: Optional[str] = None
    order_approved_at: Optional[str] = None
    order_delivered_carrier_date: Optional[str] = None
    order_delivered_customer_date: Optional[str] = None
    order_estimated_delivery_date: Optional[str] = None
    source_row: int = 0


class ItemRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_id: str
    order_item_id: int
    product_id: str
    seller_id: str
    shipping_limit_date: str
    price: Decimal
    freight_value: Decimal
    source_row: int = 0


class SellerRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    seller_id: str
    seller_zip_code_prefix: Optional[str] = None
    seller_city: Optional[str] = None
    seller_state: Optional[str] = None
    source_row: int = 0


class ProductRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_id: str
    product_category_name: Optional[str] = None
    product_name_lenght: Optional[float] = None
    product_description_lenght: Optional[float] = None
    product_photos_qty: Optional[float] = None
    product_weight_g: Optional[float] = None
    product_length_cm: Optional[float] = None
    product_height_cm: Optional[float] = None
    product_width_cm: Optional[float] = None
    source_row: int = 0


class CustomerRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: str
    customer_unique_id: str
    customer_zip_code_prefix: Optional[str] = None
    customer_city: Optional[str] = None
    customer_state: Optional[str] = None
    source_row: int = 0


class PaymentRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_id: str
    payment_sequential: int
    payment_type: str
    payment_installments: int
    payment_value: Decimal
    source_row: int = 0


class RepositoryProtocol(Protocol):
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
