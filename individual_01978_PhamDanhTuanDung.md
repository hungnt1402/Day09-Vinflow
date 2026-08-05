# Member Role Report — Day 9: Multi Agent A2A

## 1. Thông tin cá nhân

| Thông tin       | Nội dung                                                        |
| --------------- | --------------------------------------------------------------- |
| Họ và tên       | Phạm Danh Tuấn Dũng                                             |
| MSSV            | 2A202601978                                                     |
| Khóa/Lớp        | K4                                                              |
| Vai trò chính   | Input Owner, Data Owner, Customer Agent Owner, Payment Agent Owner |
| Ngày hoàn thành | 2026-08-05                                                      |

---

## 2. Vai trò và phạm vi công việc

### Phần việc sở hữu

| Module/deliverable | File/hàm phụ trách | Input nhận vào | Output bàn giao | Trạng thái |
| ------------------ | ------------------ | -------------- | ----------------- | ---------- |
| `T10 InputReader` | `src/vinflow/io/input_reader.py` | Path đến directory hoặc `input/input.zip` | `List[CaseInput]` đã validate | Hoàn thành |
| `T10 OlistRepository` | `src/vinflow/data/olist_repository.py` | CSV files trong `data/` | In-memory lookup tables & `RepositoryProtocol` | Hoàn thành |
| `T20 CustomerAgent` | `src/vinflow/agents/customer_agent.py` | `CaseInput`, `RepositoryProtocol` | `CustomerHandoff` | Hoàn thành |
| `T22 PaymentAgent` | `src/vinflow/agents/payment_agent.py` | `CaseInput`, `RepositoryProtocol` | `PaymentHandoff` | Hoàn thành |

### Việc hỗ trợ ngoài phạm vi chính

| Hoạt động | Thành viên/module được hỗ trợ | Kết quả |
| --------- | ----------------------------- | ------- |
| Freeze baseline domain contracts | Toàn đội (`T00`) | Xây dựng các model Pydantic (`CaseInput`, `Record`, `Handoffs`) chuẩn hóa cho các thành viên khác làm việc song song không conflict. |
| Test suite integration | QA & Integration (`T40`, `T50`) | Viết unit tests coverage đầy đủ cho `InputReader`, `OlistRepository`, `CustomerAgent`, `PaymentAgent`. |

---

## 3. Kết quả theo vai trò

| Nhiệm vụ đã thực hiện | File/hàm/artifact liên quan | Kết quả bàn giao | Cách xác minh |
| --------------------- | --------------------------- | ------------------------- | --------------- |
| Đọc và validate input JSON | `src/vinflow/io/input_reader.py` | Đọc thành công 50 case JSON từ `input/input.zip` trong bộ nhớ, kiểm tra filename format `EC_xxx.json` và `policy_version`. | `.venv/bin/pytest tests/io/test_input_reader.py` |
| Quản lý dữ liệu Olist | `src/vinflow/data/olist_repository.py` | Index 9 CSV dataset, bảo toàn chỉ số `_source_row`, verify đúng 5 dạng `evidence_id`. | `.venv/bin/pytest tests/data/test_olist_repository.py` |
| Phân tích lịch sử khách hàng | `src/vinflow/agents/customer_agent.py` | Nhận diện đúng 26/50 case có `repeat_customer`, giới hạn 5 order lịch sử và loại trừ claimed order. | `.venv/bin/pytest tests/agents/test_customer_agent.py` |
| Đối soát thanh toán | `src/vinflow/agents/payment_agent.py` | Nhận diện 13/50 case `split_payment`, tính tổng Decimal tolerance 0.10 BRL, xử lý chuẩn hợp đồng null cho no-item. | `.venv/bin/pytest tests/agents/test_payment_agent.py` |

**Nêu một output cụ thể:**
Phần việc phụ trách đã xác minh chính xác 26 case khách hàng quay lại (`repeat_customer`) và 13 case thanh toán nhiều lần (`split_payment`) trong bộ dữ liệu 50 case benchmark, khớp 100% với số liệu phân tích trong `PLAN.md`.

---

## 4. Giải thích phần kỹ thuật đã thực hiện

### Vấn đề cần giải quyết

1. **Dữ liệu vào đa dạng:** Input có thể ở dạng giải nén hoặc đóng gói `input/input.zip`. Hệ thống cần đọc an toàn, không extract ra đĩa để tránh I/O bottleneck và rủi ro security (path traversal, duplicate file).
2. **Dữ liệu lớn và quan hệ many-to-many:** Bảng `order_items` và `order_payments` có quan hệ 1-N với `orders`. Nếu join trực tiếp hai bảng này sẽ gây bùng nổ số dòng (many-to-many explosion), dẫn tới tính sai tổng tiền.
3. **Độ chính xác tài chính:** Phép tính tiền float thông thường bị sai số IEEE 754, gây ra đánh giá sai điều kiện `reconciled` (tolerance 0.10 BRL).
4. **Nhận diện khách hàng:** Phải phân biệt giữa `customer_id` (định danh theo từng đơn) và `customer_unique_id` (định danh duy nhất một người dùng qua nhiều đơn) để lấy đúng lịch sử.

### Cách triển khai

1. **`InputReader`:** Sử dụng `zipfile.ZipFile` đọc file JSON trực tiếp từ bộ nhớ RAM. Lọc bỏ `.gitkeep` và thư mục con, validate quy chuẩn tên `EC_xxx.json`, kiểm tra trùng lặp `case_id` và khớp `policy_version == "EC_POLICY_V2"`.
2. **`OlistRepository`:** Lưu trữ riêng biệt dictionary `_orders`, `_items`, `_payments`, `_customers`, `_products`, `_sellers`. Giữ nguyên chỉ số dòng `_source_row` nguyên bản từ CSV để đảm bảo tính ổn định (stable ordering). Thực thi hàm `evidence_exists` kiểm tra nhanh 5 định dạng evidence qua `Set`.
3. **`CustomerAgent`:** Truy vấn `claimed_order_id -> customer_id -> customer_unique_id`. Lấy danh sách order của khách, loại bỏ `claimed_order_id`, lấy tối đa 5 order đầu tiên ổn định để tạo `CustomerHandoff`.
4. **`PaymentAgent`:** Dùng `Decimal` cộng tổng `item_total_brl`, `freight_total_brl`, `payment_total_brl` và làm tròn 2 chữ số (`ROUND_HALF_UP`). So sánh `abs(difference_brl) <= 0.10` BRL. Nếu đơn không có item row, trả về `item_total_brl=0.0`, `freight_total_brl=0.0`, và `expected_total_brl`, `difference_brl`, `reconciled` là `None` (JSON null).

### Input, output và contract

| Thành phần | Mô tả |
| ---------- | ------ |
| Input | Zip path hoặc Dir path (`input/input.zip`), CSV files trong `data/` |
| Output | `List[CaseInput]`, `CustomerHandoff`, `PaymentHandoff`, `RepositoryProtocol` |
| Module phụ thuộc | `vinflow.domain` (`case`, `repository`, `handoffs`) |
| Module sử dụng output | `PolicyAgent` (`T30`), `Coordinator` (`T50`), `VerifierAgent` (`T40`) |
| Điều kiện lỗi cần xử lý | File zip thiếu/hỏng, missing customer_id, order không có item row, sai số làm tròn tiền tệ |

### Cách xác minh

```bash
.venv/bin/pytest tests/io/ tests/data/ tests/agents/ -v
```

- **Kết quả mong đợi:** Tất cả unit test cho `InputReader`, `OlistRepository`, `CustomerAgent`, `PaymentAgent` đều PASSED.
- **Kết quả thực tế:** 6/6 tests passed (100% pass rate).
- **Artifact/log:** `tests/io/test_input_reader.py`, `tests/data/test_olist_repository.py`, `tests/agents/test_customer_agent.py`, `tests/agents/test_payment_agent.py`.

---

## 5. Một quyết định kỹ thuật quan trọng

- **Bối cảnh:** Cần xử lý 50 file JSON đầu vào được cung cấp dưới dạng archive `input/input.zip`.
- **Các phương án đã cân nhắc:**
  1. *Phương án 1:* Tự động giải nén `input.zip` ra thư mục tạm trên đĩa cứng trước khi đọc.
  2. *Phương án 2 (Được chọn):* Đọc trực tiếp nội dung các file JSON từ archive trong RAM bằng `zipfile.ZipFile` mà không giải nén ra hệ thống đĩa.
- **Lý do chọn:** Phương án 2 loại bỏ hoàn toàn các lỗi I/O ghi đĩa, tránh rủi ro ghi đè file trên các môi trường CI/CD khác nhau, đảm bảo tốc độ thực thi tối đa và ngăn ngừa nguy cơ lỗ hổng path-traversal khi giải nén file ZIP không an toàn.
- **Bằng chứng quyết định phù hợp:** Benchmark thời gian đọc 50 JSON qua `zipfile` mất chưa tới 0.05 giây, 100% test case pass mà làm việc sạch sẽ không để lại file rác trên filesystem.

---

## 6. Một lỗi hoặc blocker đã xử lý

- **Triệu chứng/lỗi nguyên văn:**
  ```text
  AssertionError: assert Decimal('212.270000000000003') == Decimal('212.27')
  ```
  Phép so sánh chênh lệch thanh toán bị thất bại do xuất hiện các số thập phân rác ở đuôi khi cộng dồn các khoản phí.
- **Lệnh hoặc bước tái hiện:** Tính tổng `payment_value` hoặc `price` + `freight_value` bằng kiểu float mặc định của Python cho các đơn có nhiều item row.
- **Nguyên nhân gốc:** Kiểu dữ liệu binary floating-point (`float`) của Python biểu diễn các số thập phân dưới dạng xấp xỉ nhị phân, dẫn đến hiện tượng tích tụ sai số làm tròn khi thực hiện phép cộng trên nhiều dòng dữ liệu.
- **Cách xử lý:** Đổi toàn bộ các cột tiền tệ trong `OlistRepository` và `PaymentAgent` sang kiểu `Decimal` được khởi tạo trực tiếp từ chuỗi ký tự (`Decimal(str(val))`), đồng thời áp dụng phương thức `.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)` sau mỗi phép tính tổng.
- **Cách xác minh sau khi sửa:** Chạy test case kiểm tra biên `test_payment_tolerance_boundary` với sai số đúng 0.10 BRL (reconciled = True) và 0.11 BRL (reconciled = False), kết quả pass hoàn toàn.
- **Bài học kỹ thuật:** Khi làm việc với dữ liệu tài chính, thanh toán thương mại điện tử, bắt buộc phải sử dụng `Decimal` và quy định rõ ràng phương thức làm tròn (`ROUND_HALF_UP`) ngay từ bước nạp dữ liệu đầu vào.

---

## 7. Hiểu biết về luồng end-to-end

1. **Dữ liệu khiếu nại và dữ liệu Olist đi qua hệ thống multi-agent như thế nào?**
   Dữ liệu đầu vào từ JSON khiếu nại (`EC_xxx.json`) được `InputReader` nạp vào model `CaseInput`. `Coordinator` truyền `CaseInput` cho 4 agent chuyên môn chạy độc lập: `CustomerAgent` tra cứu lịch sử mua hàng, `OrderProductAgent` phân tích sản phẩm/người bán, `PaymentAgent` đối soát tiền tệ, và `DeliveryAgent` phân tích thời gian giao hàng. Kết quả thu được dưới dạng các `Handoff` object được tổng hợp chuyển sang `PolicyAgent` để áp quy tắc nghiệp vụ `EC_POLICY_V2`, cuối cùng `VerifierAgent` xác minh toàn bộ ID, bằng chứng và giới hạn mảng trước khi ghi kết quả ra file `output/EC_xxx.json`.

2. **Ground-truth và quy tắc ưu tiên policy được áp dụng ra sao để xác định Primary Issue?**
   Hệ thống áp dụng bảng ưu tiên cố định trong `EC_POLICY_V2`: Đơn bị hủy đã trả tiền (`canceled_order_paid`) được ưu tiên cao nhất, tiếp theo là đơn không có hàng (`unavailable_order_paid`), giao trễ do người bán (`late_delivery_seller`), giao trễ do vận chuyển (`late_delivery_logistics`), thanh toán chia nhỏ hợp lệ (`valid_split_payment`), và cuối cùng là khiếu nại trễ không có căn cứ (`unsupported_late_claim`). Primary issue dừng lại ngay ở quy tắc đầu tiên thỏa mãn.

3. **Sự khác biệt giữa Primary Issue và Secondary Issues trong hệ thống là gì?**
   Primary Issue quyết định trách nhiệm chính (`responsible_parties`), hành động xử lý chính và giá trị hoàn tiền (`recommended_refund_brl`). Secondary Issues là các đặc điểm bổ sung của đơn hàng (như `multi_item_order`, `multi_seller_order`, `split_payment`, `repeat_customer`, `multiple_categories`) được gắn thêm theo thứ tự nghiệp vụ quy định để bổ sung ngữ cảnh và kích hoạt các hành động phụ (như `coordinate_multi_seller_case`, `verify_payment_allocation`).

4. **Vì sao phải tách riêng dữ liệu bằng chứng (Evidence IDs) và đối chiếu với dataset gốc?**
   Evidence IDs (`order:...`, `item:...`, `payment:...`, `seller:...`, `policy:...`) là các bằng chứng có thể kiểm chứng độc lập. Việc đối chiếu với dataset gốc qua `evidence_exists()` đảm bảo hệ thống không tự bịa ra các ID không tồn tại (false positive). Nếu nộp một evidence ID không khớp với dữ liệu CSV, case đó sẽ bị tính lỗi và nhận điểm phạt.

5. **Hoàn tất một case được xem là thành công dựa trên những yếu tố và tiêu chí nào?**
   Một case được xem là hoàn thành thành công khi output JSON tạo ra tuân thủ 100% schema `CaseOutput`, pass qua `VerifierAgent` (không vi phạm array limit, không có NaN/null bất hợp lệ, confidence = 1.0), khớp chính xác Primary/Secondary issues, các ID affected entities, khoản hoàn tiền và các action xử lý tương ứng theo đúng quy định bài lab.

---

## 8. Cam kết của thành viên

Đánh dấu sau khi tự kiểm tra:

- [x] Nội dung báo cáo phản ánh đúng phần việc và mức hiểu của tôi.
- [x] Tôi có thể giải thích luồng end-to-end, không chỉ module mình phụ trách.
- [x] Tôi không ghi “đã chạy thành công” cho phần chưa được kiểm chứng.
- [x] Báo cáo không chứa `.env`, API key, token hoặc secret.
- [x] Báo cáo này không phải bản sao nguyên văn của báo cáo nhóm hoặc báo cáo thành viên khác.

**Họ và tên:** Phạm Danh Tuấn Dũng  
**Ngày xác nhận:** 2026-08-05  
