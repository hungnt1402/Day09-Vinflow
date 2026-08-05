"""Olist Repository for indexing and querying Olist CSV datasets."""

from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Optional, Set, Union
import pandas as pd

from vinflow.domain.repository import (
    CustomerRecord,
    ItemRecord,
    OrderRecord,
    PaymentRecord,
    ProductRecord,
    RepositoryProtocol,
    SellerRecord,
)

VALID_POLICY_ROOT_CAUSES: Set[str] = {
    "SELLER_HANDOFF_AFTER_LIMIT",
    "CARRIER_DELIVERED_AFTER_ESTIMATE",
    "ORDER_CANCELED_AFTER_PAYMENT",
    "ORDER_UNAVAILABLE_AFTER_PAYMENT",
    "MULTIPLE_PAYMENTS_RECONCILED",
    "DELIVERY_WITHIN_ESTIMATE",
}


def _clean_str(val) -> Optional[str]:
    """Convert pandas NaN / NaT / None / empty string to None or clean string."""
    if pd.isna(val) or val is None:
        return None
    s = str(val).strip()
    return s if s else None


def _clean_float(val) -> Optional[float]:
    """Convert pandas NaN / None to float or None."""
    if pd.isna(val) or val is None:
        return None
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


def _to_decimal(val) -> Decimal:
    """Convert value to Decimal accurately."""
    if pd.isna(val) or val is None:
        return Decimal("0.00")
    return Decimal(str(val))


class OlistRepository(RepositoryProtocol):
    """Loads Olist CSV files into in-memory indices for high-performance lookup."""

    def __init__(self, data_dir: Union[str, Path]):
        self.data_dir = Path(data_dir)
        if not self.data_dir.exists():
            raise FileNotFoundError(f"Data directory does not exist: {self.data_dir}")

        # Primary storage tables
        self._orders: Dict[str, OrderRecord] = {}
        self._items: Dict[str, List[ItemRecord]] = {}
        self._payments: Dict[str, List[PaymentRecord]] = {}
        self._customers: Dict[str, CustomerRecord] = {}
        self._customer_orders: Dict[str, List[OrderRecord]] = {}
        self._products: Dict[str, ProductRecord] = {}
        self._sellers: Dict[str, SellerRecord] = {}

        # Fast set lookups for evidence verification
        self._item_evidence_set: Set[str] = set()
        self._payment_evidence_set: Set[str] = set()

        self._load_datasets()

    def _load_datasets(self) -> None:
        """Load and index all required CSV files."""
        self._load_orders()
        self._load_customers()
        self._load_items()
        self._load_payments()
        self._load_products()
        self._load_sellers()

    def _load_orders(self) -> None:
        file_path = self.data_dir / "olist_orders_dataset.csv"
        df = pd.read_csv(file_path, dtype=str)
        req_cols = {"order_id", "customer_id", "order_status", "order_purchase_timestamp", "order_estimated_delivery_date"}
        if not req_cols.issubset(df.columns):
            raise ValueError(f"Missing required columns in {file_path.name}: {req_cols - set(df.columns)}")

        records = df.to_dict("records")
        for idx, row in enumerate(records):
            order_id = str(row["order_id"])
            customer_id = str(row["customer_id"])

            record = OrderRecord(
                order_id=order_id,
                customer_id=customer_id,
                order_status=str(row["order_status"]),
                order_purchase_timestamp=str(row["order_purchase_timestamp"]),
                order_approved_at=_clean_str(row.get("order_approved_at")),
                order_delivered_carrier_date=_clean_str(row.get("order_delivered_carrier_date")),
                order_delivered_customer_date=_clean_str(row.get("order_delivered_customer_date")),
                order_estimated_delivery_date=str(row["order_estimated_delivery_date"]),
                source_row=idx,
            )
            self._orders[order_id] = record

    def _load_customers(self) -> None:
        file_path = self.data_dir / "olist_customers_dataset.csv"
        df = pd.read_csv(file_path, dtype=str)
        req_cols = {"customer_id", "customer_unique_id", "customer_zip_code_prefix", "customer_city", "customer_state"}
        if not req_cols.issubset(df.columns):
            raise ValueError(f"Missing required columns in {file_path.name}: {req_cols - set(df.columns)}")

        records = df.to_dict("records")
        for idx, row in enumerate(records):
            customer_id = str(row["customer_id"])
            customer_unique_id = str(row["customer_unique_id"])

            record = CustomerRecord(
                customer_id=customer_id,
                customer_unique_id=customer_unique_id,
                customer_zip_code_prefix=str(row["customer_zip_code_prefix"]),
                customer_city=str(row["customer_city"]),
                customer_state=str(row["customer_state"]),
                source_row=idx,
            )
            self._customers[customer_id] = record

        # Link orders to customer_unique_id
        for order in self._orders.values():
            cust = self._customers.get(order.customer_id)
            if cust:
                uid = cust.customer_unique_id
                if uid not in self._customer_orders:
                    self._customer_orders[uid] = []
                self._customer_orders[uid].append(order)

        # Sort each customer's orders by source_row
        for uid in self._customer_orders:
            self._customer_orders[uid].sort(key=lambda o: o.source_row)

    def _load_items(self) -> None:
        file_path = self.data_dir / "olist_order_items_dataset.csv"
        df = pd.read_csv(file_path)
        req_cols = {"order_id", "order_item_id", "product_id", "seller_id", "shipping_limit_date", "price", "freight_value"}
        if not req_cols.issubset(df.columns):
            raise ValueError(f"Missing required columns in {file_path.name}: {req_cols - set(df.columns)}")

        records = df.to_dict("records")
        for idx, row in enumerate(records):
            order_id = str(row["order_id"])
            item_seq = int(row["order_item_id"])

            record = ItemRecord(
                order_id=order_id,
                order_item_id=item_seq,
                product_id=str(row["product_id"]),
                seller_id=str(row["seller_id"]),
                shipping_limit_date=str(row["shipping_limit_date"]),
                price=_to_decimal(row["price"]),
                freight_value=_to_decimal(row["freight_value"]),
                source_row=idx,
            )
            if order_id not in self._items:
                self._items[order_id] = []
            self._items[order_id].append(record)
            self._item_evidence_set.add(f"{order_id}:{item_seq}")

        # Sort items by order_item_id
        for order_id in self._items:
            self._items[order_id].sort(key=lambda item: item.order_item_id)

    def _load_payments(self) -> None:
        file_path = self.data_dir / "olist_order_payments_dataset.csv"
        df = pd.read_csv(file_path)
        req_cols = {"order_id", "payment_sequential", "payment_type", "payment_installments", "payment_value"}
        if not req_cols.issubset(df.columns):
            raise ValueError(f"Missing required columns in {file_path.name}: {req_cols - set(df.columns)}")

        records = df.to_dict("records")
        for idx, row in enumerate(records):
            order_id = str(row["order_id"])
            pay_seq = int(row["payment_sequential"])

            record = PaymentRecord(
                order_id=order_id,
                payment_sequential=pay_seq,
                payment_type=str(row["payment_type"]),
                payment_installments=int(row["payment_installments"]),
                payment_value=_to_decimal(row["payment_value"]),
                source_row=idx,
            )
            if order_id not in self._payments:
                self._payments[order_id] = []
            self._payments[order_id].append(record)
            self._payment_evidence_set.add(f"{order_id}:{pay_seq}")

        # Sort payments by payment_sequential
        for order_id in self._payments:
            self._payments[order_id].sort(key=lambda pay: pay.payment_sequential)

    def _load_products(self) -> None:
        file_path = self.data_dir / "olist_products_dataset.csv"
        df = pd.read_csv(file_path)
        req_cols = {"product_id"}
        if not req_cols.issubset(df.columns):
            raise ValueError(f"Missing required columns in {file_path.name}: {req_cols - set(df.columns)}")

        records = df.to_dict("records")
        for idx, row in enumerate(records):
            product_id = str(row["product_id"])
            record = ProductRecord(
                product_id=product_id,
                product_category_name=_clean_str(row.get("product_category_name")),
                product_name_lenght=_clean_float(row.get("product_name_lenght")),
                product_description_lenght=_clean_float(row.get("product_description_lenght")),
                product_photos_qty=_clean_float(row.get("product_photos_qty")),
                product_weight_g=_clean_float(row.get("product_weight_g")),
                product_length_cm=_clean_float(row.get("product_length_cm")),
                product_height_cm=_clean_float(row.get("product_height_cm")),
                product_width_cm=_clean_float(row.get("product_width_cm")),
                source_row=idx,
            )
            self._products[product_id] = record

    def _load_sellers(self) -> None:
        file_path = self.data_dir / "olist_sellers_dataset.csv"
        df = pd.read_csv(file_path, dtype=str)
        req_cols = {"seller_id", "seller_zip_code_prefix", "seller_city", "seller_state"}
        if not req_cols.issubset(df.columns):
            raise ValueError(f"Missing required columns in {file_path.name}: {req_cols - set(df.columns)}")

        records = df.to_dict("records")
        for idx, row in enumerate(records):
            seller_id = str(row["seller_id"])
            record = SellerRecord(
                seller_id=seller_id,
                seller_zip_code_prefix=str(row["seller_zip_code_prefix"]),
                seller_city=str(row["seller_city"]),
                seller_state=str(row["seller_state"]),
                source_row=idx,
            )
            self._sellers[seller_id] = record

    # Repository Protocol Implementations

    def get_order(self, order_id: str) -> Optional[OrderRecord]:
        return self._orders.get(order_id)

    def get_items(self, order_id: str) -> List[ItemRecord]:
        return list(self._items.get(order_id, []))

    def get_payments(self, order_id: str) -> List[PaymentRecord]:
        return list(self._payments.get(order_id, []))

    def get_customer(self, customer_id: str) -> Optional[CustomerRecord]:
        return self._customers.get(customer_id)

    def get_customer_orders(self, customer_unique_id: str) -> List[OrderRecord]:
        return list(self._customer_orders.get(customer_unique_id, []))

    def get_products(self, product_ids: List[str]) -> List[ProductRecord]:
        res = []
        for pid in product_ids:
            p = self._products.get(pid)
            if p:
                res.append(p)
        return res

    def get_sellers(self, seller_ids: List[str]) -> List[SellerRecord]:
        res = []
        for sid in seller_ids:
            s = self._sellers.get(sid)
            if s:
                res.append(s)
        return res

    def evidence_exists(self, evidence_id: str) -> bool:
        """Verify whether an evidence string exists in canonical dataset format."""
        if not isinstance(evidence_id, str):
            return False

        parts = evidence_id.split(":", 2)
        prefix = parts[0]

        if prefix == "order" and len(parts) == 2:
            return parts[1] in self._orders
        elif prefix == "item" and len(parts) == 3:
            return f"{parts[1]}:{parts[2]}" in self._item_evidence_set
        elif prefix == "payment" and len(parts) == 3:
            return f"{parts[1]}:{parts[2]}" in self._payment_evidence_set
        elif prefix == "seller" and len(parts) == 2:
            return parts[1] in self._sellers
        elif prefix == "policy" and len(parts) == 2:
            return parts[1] in VALID_POLICY_ROOT_CAUSES

        return False
