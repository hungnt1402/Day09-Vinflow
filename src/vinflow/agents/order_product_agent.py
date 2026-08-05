from typing import Dict, List, Optional, Set
from pydantic import BaseModel, ConfigDict, Field

from vinflow.domain.agents import LLMClientProtocol
from vinflow.domain.case import CaseInput
from vinflow.domain.handoffs import OrderProductHandoff
from vinflow.domain.repository import ItemRecord, ProductRecord, RepositoryProtocol, SellerRecord

# System prompt for OrderProductAgent
ORDER_PRODUCT_SYSTEM_PROMPT = """Bạn là Order & Product Agent trong hệ thống multi-agent thương mại điện tử.
Nhiệm vụ của bạn là phân tích chi tiết đơn hàng, các sản phẩm (items), người bán (sellers), mã sản phẩm (products) và danh mục sản phẩm (categories).

Quy tắc phân tích:
1. Đơn hàng không có item (has_items = false): item_ids, seller_ids, product_ids, category_names là mảng rỗng; các cờ is_multi_item, is_multi_seller, has_multiple_categories là false.
2. Nếu có items:
   - Sắp xếp items theo order_item_id tăng dần.
   - item_ids dạng `<order_id>:<order_item_id>`.
   - Lấy danh sách seller_ids và product_ids độc nhất (unique) theo thứ tự xuất hiện đầu tiên.
   - Lấy danh sách category_names độc nhất (loại bỏ null/rỗng) theo thứ tự xuất hiện đầu tiên, giữ nguyên tên gốc tiếng Bồ Đào Nha trong CSV.
   - is_multi_item = true nếu tổng số item row >= 2.
   - is_multi_seller = true nếu số seller độc nhất >= 2.
   - has_multiple_categories = true nếu số danh mục hợp lệ độc nhất >= 2.
"""

MAX_ITEM_IDS = 5
MAX_SELLER_IDS = 3
MAX_PRODUCT_IDS = 5
MAX_CATEGORY_NAMES = 5


class OrderProductLLMResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    analysis_summary: str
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


class OrderProductAgent:
    """Agent responsible for analyzing orders, items, products, and sellers."""

    async def investigate(
        self,
        case: CaseInput,
        repository: RepositoryProtocol,
        llm: LLMClientProtocol,
    ) -> OrderProductHandoff:
        claimed_order_id = case.customer_request.claimed_order_id

        # 1. Fetch raw facts from repository
        order = repository.get_order(claimed_order_id)
        raw_items = repository.get_items(claimed_order_id)

        # Sort items strictly by order_item_id
        items: List[ItemRecord] = sorted(raw_items, key=lambda x: x.order_item_id)

        warnings: List[str] = []
        source_refs: List[str] = []

        if order is not None:
            source_refs.append(f"orders:{claimed_order_id}")
        else:
            warnings.append(f"Order {claimed_order_id} not found in repository")

        if not items:

            # No-item case (e.g. EC_012, EC_031, etc.)
            canonical_item_ids: List[str] = []
            canonical_seller_ids: List[str] = []
            canonical_product_ids: List[str] = []
            canonical_category_names: List[str] = []
            has_items = False
            item_count = 0
            seller_count = 0
            product_count = 0
            category_count = 0
            is_multi_item = False
            is_multi_seller = False
            has_multiple_categories = False
            warnings.append(f"Order {claimed_order_id} has no item rows")
        else:
            has_items = True
            item_count = len(items)
            source_refs.extend([f"order_items:{claimed_order_id}:{it.order_item_id}" for it in items])

            # Construct canonical item IDs
            full_item_ids = [f"{claimed_order_id}:{it.order_item_id}" for it in items]

            # Unique sellers (stable order of appearance)
            full_seller_ids: List[str] = []
            seen_sellers: Set[str] = set()
            for it in items:
                if it.seller_id not in seen_sellers:
                    seen_sellers.add(it.seller_id)
                    full_seller_ids.append(it.seller_id)

            # Unique products (stable order of appearance)
            full_product_ids: List[str] = []
            seen_products: Set[str] = set()
            for it in items:
                if it.product_id not in seen_products:
                    seen_products.add(it.product_id)
                    full_product_ids.append(it.product_id)

            # Fetch product records to get raw category names
            product_records = repository.get_products(full_product_ids)
            product_map: Dict[str, ProductRecord] = {p.product_id: p for p in product_records}

            # Unique non-null categories (stable order of appearance)
            full_category_names: List[str] = []
            seen_categories: Set[str] = set()
            for pid in full_product_ids:
                prod = product_map.get(pid)
                if prod and prod.product_category_name:
                    cat = prod.product_category_name.strip()
                    if cat and cat not in seen_categories:
                        seen_categories.add(cat)
                        full_category_names.append(cat)

            # Record source refs for sellers and products
            for sid in full_seller_ids:
                source_refs.append(f"sellers:{sid}")
            for pid in full_product_ids:
                source_refs.append(f"products:{pid}")

            seller_count = len(full_seller_ids)
            product_count = len(full_product_ids)
            category_count = len(full_category_names)

            is_multi_item = item_count >= 2
            is_multi_seller = seller_count >= 2
            has_multiple_categories = category_count >= 2

            # Truncate arrays for presentation based on README caps (stable-first-N)
            canonical_item_ids = full_item_ids[:MAX_ITEM_IDS]
            canonical_seller_ids = full_seller_ids[:MAX_SELLER_IDS]
            canonical_product_ids = full_product_ids[:MAX_PRODUCT_IDS]
            canonical_category_names = full_category_names[:MAX_CATEGORY_NAMES]

        # 2. Invoke LLM for structured analysis
        payload = {
            "case_id": case.case_id,
            "claimed_order_id": claimed_order_id,
            "order_status": order.order_status if order else "unknown",
            "items": [
                {
                    "order_item_id": it.order_item_id,
                    "product_id": it.product_id,
                    "seller_id": it.seller_id,
                    "price": str(it.price),
                    "freight_value": str(it.freight_value),
                }
                for it in items
            ],
            "canonical_facts": {
                "has_items": has_items,
                "item_count": item_count,
                "seller_count": seller_count,
                "product_count": product_count,
                "category_count": category_count,
                "is_multi_item": is_multi_item,
                "is_multi_seller": is_multi_seller,
                "has_multiple_categories": has_multiple_categories,
            },
        }

        try:
            llm_response = await llm.parse(
                agent_name="OrderProductAgent",
                system_prompt=ORDER_PRODUCT_SYSTEM_PROMPT,
                payload=payload,
                response_model=OrderProductLLMResponse,
            )
            # Log analysis summary if present
            _ = llm_response.analysis_summary
        except Exception as e:
            warnings.append(f"LLM parse failed, falling back to deterministic facts: {str(e)}")

        # 3. Assemble final handoff with deterministic cross-check
        # Deterministic ground truth strictly overrides LLM outputs to guarantee zero hallucinations
        handoff = OrderProductHandoff(
            case_id=case.case_id,
            claimed_order_id=claimed_order_id,
            item_ids=canonical_item_ids,
            seller_ids=canonical_seller_ids,
            product_ids=canonical_product_ids,
            category_names=canonical_category_names,
            has_items=has_items,
            item_count=item_count,
            seller_count=seller_count,
            product_count=product_count,
            category_count=category_count,
            is_multi_item=is_multi_item,
            is_multi_seller=is_multi_seller,
            has_multiple_categories=has_multiple_categories,
            source_refs=source_refs,
            warnings=warnings,
        )

        return handoff
