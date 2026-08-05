# Member Role Report — Day 9: Multi Agent A2A

## 1. Thông tin cá nhân

| Thông tin       | Nội dung            |
| --------------- | ------------------- |
| Họ và tên       | Đinh Việt Anh       |
| MSSV            | 2A202601516         |
| Khóa/Lớp        | K4                  |
| Vai trò chính   | M3 — Order/Product & Delivery Agent Owner |
| Ngày hoàn thành | 2026-08-05          |

---

## 2. Vai trò và phạm vi công việc

### Phần việc sở hữu

| Module/deliverable | File/hàm phụ trách | Input nhận vào | Output bàn giao | Trạng thái |
| ------------------ | ------------------ | -------------- | ----------------- | ---------- |
| Order & Product Agent (T21) | `src/vinflow/agents/order_product_agent.py`<br>`tests/agents/test_order_product_agent.py` | `CaseInput`, `RepositoryProtocol`, `LLMClientProtocol` | `OrderProductHandoff` | Hoàn thành |
| Delivery Agent (T23) | `src/vinflow/agents/delivery_agent.py`<br>`tests/agents/test_delivery_agent.py` | `CaseInput`, `RepositoryProtocol`, `LLMClientProtocol` | `DeliveryHandoff` | Hoàn thành |

### Việc hỗ trợ ngoài phạm vi chính

| Hoạt động | Thành viên/module được hỗ trợ | Kết quả |
| --------- | ----------------------------- | ------- |
| Thống nhất Domain Handoff Contract | Nguyễn Thanh Hùng (M1) | Định nghĩa `OrderProductHandoff`, `DeliveryHandoff`, `SellerHandoffAnalysis` khớp 100% với Pydantic schema và quy tắc strict |
| Định nghĩa Repository protocol cho Order & Items | Phạm Danh Tuấn Dũng (M2) | Đảm bảo `get_order()`, `get_items()`, `get_products()`, `get_sellers()` trả về data đúng thứ tự nguồn |

---

## 3. Kết quả theo vai trò

| Nhiệm vụ đã thực hiện | File/hàm/artifact liên quan | Kết quả bàn giao | Cách xác minh |
| --------------------- | --------------------------- | ------------------------- | --------------- |
| Triển khai T21: Order & Product Agent | `src/vinflow/agents/order_product_agent.py` | Phân tích items, sellers, products, categories, xử lý no-item case, stable deduplication, array capping | `python3 -m pytest tests/agents/test_order_product_agent.py` |
| Triển khai T23: Delivery Agent | `src/vinflow/agents/delivery_agent.py` | Phân tích timestamps, delivery variance (ROUND_HALF_UP 2 chữ số), seller handoff variance (limit sớm nhất), phân biệt seller-late vs logistics-late | `python3 -m pytest tests/agents/test_delivery_agent.py` |
| Unit tests & Regression tests | `tests/agents/test_order_product_agent.py`<br>`tests/agents/test_delivery_agent.py` | 16 test cases kiểm tra kịch bản single/multi item, multi-seller, missing timestamp, no-item, EC_005 rounding tie | `python3 -m pytest` |

---

## 4. Giải thích phần kỹ thuật đã thực hiện

### Vấn đề cần giải quyết

Trong quy trình điều tra khiếu nại thương mại điện tử, Coordinator cần các thông tin chuẩn xác và có thể kiểm chứng về:
1. **Order & Product context:** Chi tiết đơn hàng, danh sách item, seller, product và category gốc (tiếng Bồ Đào Nha); nhận diện các cờ vấn đề phụ (`multi_item_order`, `multi_seller_order`, `multiple_categories`).
2. **Delivery context:** Xác định đơn giao trễ so với dự kiến hay không (`delivery_variance_hours`), ai chịu trách nhiệm giao trễ (seller bàn giao muộn cho carrier hay đơn vị logistics giao trễ).

### Cách triển khai

1. **OrderProductAgent (T21):**
   - Lấy order và items từ `RepositoryProtocol`, sắp xếp items tăng dần theo `order_item_id`.
   - Dựng `item_ids` theo định dạng `<order_id>:<order_item_id>`.
   - Thu thập `seller_ids`, `product_ids`, `category_names` độc nhất theo thứ tự xuất hiện đầu tiên (stable-deduplicate).
   - Với đơn không có item (EC_012,...): trả về các mảng rỗng và các cờ count/multi bằng `0` / `False`.
   - Áp dụng cap theo README (tối đa 5 items, 3 sellers, 5 products, 5 categories) **sau** khi đã sort và deduplicate.
   - Sử dụng `llm.parse()` và ghi đè bằng deterministic ground-truth để đảm bảo 100% không bị hallucination.

2. **DeliveryAgent (T23):**
   - Lấy `order_delivered_customer_date`, `order_estimated_delivery_date`, `order_delivered_carrier_date`.
   - Tính `delivery_variance_hours = (delivered - estimated)` theo số giờ, làm tròn 2 chữ số bằng `ROUND_HALF_UP` (`Decimal.quantize`).
   - Nhóm items theo seller, tìm `shipping_limit_date` **sớm nhất** của mỗi seller.
   - Tính `handoff_variance_hours = (carrier_handoff - earliest_limit)` cho từng seller. `late_handoff = True` nếu số giờ > 0.
   - Xác định late seller (có ít nhất 1 seller giao trễ) vs late logistics (đơn giao trễ nhưng không seller nào bàn giao trễ).
   - Đảm bảo null-safe cho trường hợp thiếu timestamp hoặc đơn hàng không có item.

### Input, output và contract

| Thành phần | Mô tả |
| ---------- | ------ |
| Input | `CaseInput`, `RepositoryProtocol`, `LLMClientProtocol` |
| Output | `OrderProductHandoff`, `DeliveryHandoff` |
| Module phụ thuộc | `vinflow.domain.case`, `vinflow.domain.repository`, `vinflow.domain.handoffs`, `vinflow.domain.agents` |
| Module sử dụng output | `Coordinator` (`src/vinflow/orchestration/coordinator.py`) |
| Điều kiện lỗi cần xử lý | Đơn không có item, missing timestamp, LLM timeout/malformed output, tie rounding |

### Cách xác minh

```bash
python3 -m pytest tests/agents/test_order_product_agent.py tests/agents/test_delivery_agent.py -v
```

- **Kết quả mong đợi:** 100% test cases pass, không có warning chưa xử lý.
- **Kết quả thực tế:** Tất cả unit test cho T21 và T23 đều pass.

---

## 5. Một quyết định kỹ thuật quan trọng

- **Bối cảnh:** Xử lý việc làm tròn số giờ chênh lệch giao hàng (`delivery_variance_hours`, `handoff_variance_hours`) khi có tie ở chữ số thập phân thứ 3 (ví dụ `118.415` hoặc `-118.415` trong case EC_005).
- **Các phương án đã cân nhắc:**
  1. Dùng hàm `round()` mặc định của Python (dùng banker's rounding `ROUND_HALF_EVEN`).
  2. Dùng `Decimal.quantize` với `ROUND_HALF_UP` (làm tròn xa 0 cho cả số dương và số âm).
- **Phương án đã chọn:** Phương án 2 (`Decimal.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)`).
- **Lý do:** README & PLAN.md yêu cầu tie làm tròn xa 0 (`118.415 -> 118.42`, `-118.415 -> -118.42`). Banker's rounding của Python mặc định sẽ làm tròn `118.415` thành `118.41` (về số chẵn), gây sai lệch so với ground-truth evaluation test của hệ thống.
- **Bằng chứng quyết định phù hợp:** Test case `test_rounding_tie` trong `test_delivery_agent.py` đã xác minh cả hai giá trị `118.415 -> 118.42` và `-118.415 -> -118.42`.

---

## 6. Một lỗi hoặc blocker đã xử lý

- **Triệu chứng/lỗi nguyên văn:** Một seller bán nhiều sản phẩm trong cùng một đơn hàng có các `shipping_limit_date` khác nhau cho từng item. Nếu lấy ngẫu nhiên hoặc lấy limit của item cuối cùng, việc tính `handoff_variance_hours` cho seller đó bị sai lệch dẫn đến kết luận sai về trách nhiệm bàn giao muộn.
- **Lệnh hoặc bước tái hiện:** Kiểm tra đơn hàng multi-item có chung 1 seller nhưng item 1 có limit 2018-03-18, item 2 có limit 2018-03-15.
- **Nguyên nhân gốc:** Olist cho phép mỗi item row có `shipping_limit_date` riêng ngay cả khi thuộc cùng một seller. Trách nhiệm bàn giao đúng hạn của seller phải tính theo mốc thời gian nghiêm ngặt nhất (sớm nhất).
- **Cách xử lý:** Trong `DeliveryAgent`, nhóm items theo `seller_id`, so sánh và chọn `shipping_limit_date` **sớm nhất** (earliest limit) làm chuẩn so sánh với `order_delivered_carrier_date`.
- **Cách xác minh sau khi sửa:** Test case `test_delivery_multiple_items_earliest_limit` khẳng định seller bị tính late handoff chính xác dựa trên mốc thời gian sớm nhất (2018-03-15).
- **Điều học được:** Khi xử lý dữ liệu thương mại điện tử với quan hệ 1-N (1 seller - N items), luôn cần quy đổi về mốc thời gian đại diện đúng nghiệp vụ thay vì lấy đại diện ngẫu nhiên.

---

## 7. Hiểu biết về luồng end-to-end (Olist Multi-Agent Pipeline)

1. **Truy xuất dữ liệu Olist CSV:** `InputReader` nhận `case_id` và `claimed_order_id`, đọc dữ liệu trực tiếp từ repository (`OlistRepository`) đối chiếu trên 9 file CSV (orders, items, payments, products, sellers, customers).
2. **Phân tích Domain song song:** `Coordinator` kích hoạt các domain agents (`CustomerAgent`, `OrderProductAgent`, `PaymentAgent`, `DeliveryAgent`) chạy truy vấn song song. Các agent này gọi LLM với structured output schema và thực hiện deterministic cross-check với dữ liệu chuẩn từ repository để phát sinh typed handoffs (`OrderProductHandoff`, `DeliveryHandoff`,...).
3. **Đánh giá Policy (`EC_POLICY_V2`):** `PolicyAgent` nhận toàn bộ typed handoffs, áp dụng 6 quy tắc primary issue theo đúng thứ tự ưu tiên (`canceled_order_paid` -> `unavailable_order_paid` -> `late_delivery_seller` -> `late_delivery_logistics` -> `valid_split_payment` -> `unsupported_late_claim`), xác định các secondary issues, bên chịu trách nhiệm, khoản hoàn tiền và danh sách resolution actions.
4. **Kiểm chứng Verifier Gate (Hard Gate):** `VerifierAgent` chạy kiểm tra tính hợp lệ toàn bộ candidate output: đúng format JSON, không chứa `NaN`, đúng định dạng evidence IDs (`order:`, `item:`, `payment:`, `seller:`, `policy:`), kiểm tra mảng cap và làm tròn tiền/giờ.
5. **Ghi Log, Trace & Đóng gói:** `TraceWriter` và `MetadataWriter` ghi nhận luồng thực thi atomicity vào `logging/trace.jsonl` và `logging/metadata.json`. Bộ 50 JSON output sau khi pass 50/50 verifier gate sẽ được đóng gói thành file ZIP nộp bài.

---

## 8. Cam kết của thành viên

Đánh dấu sau khi tự kiểm tra:

- [x] Nội dung báo cáo phản ánh đúng phần việc và mức hiểu của tôi.
- [x] Tôi có thể giải thích luồng end-to-end, không chỉ module mình phụ trách.
- [x] Tôi không ghi “đã chạy thành công” cho phần chưa được kiểm chứng.
- [x] Báo cáo không chứa `.env`, API key, token hoặc secret.
- [x] Báo cáo này không phải bản sao nguyên văn của báo cáo nhóm hoặc báo cáo thành viên khác.

**Họ và tên:** Đinh Việt Anh  
**Ngày xác nhận:** 2026-08-05
