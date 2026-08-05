# Kế hoạch triển khai nhóm — Multi-Agent E-commerce Dispute Resolution

> Cập nhật theo trạng thái repo ngày 2026-08-05.
> Model runtime đã được chốt theo yêu cầu: `gpt-4o-mini`.
> `README.md` là nguồn chuẩn cho nghiệp vụ; file này là nguồn chuẩn cho kiến trúc triển khai, ownership file, thứ tự tích hợp và tiêu chí hoàn thành.

## 0. Cách dùng plan này

1. Tech Lead điền bảng thành viên ở mục 2 đúng **một lần**, commit riêng, rồi không để các thành viên khác sửa `PLAN.md`.
2. Hoàn thành và merge `T00` để freeze contract trước khi mở các nhánh song song.
3. Mỗi thành viên chỉ giao coding agent đúng package và đúng danh sách file mình sở hữu.
4. Nếu contract thiếu, thành viên dừng phần phụ thuộc, gửi đề xuất cho Contract Owner; không tự sửa file dùng chung.
5. Human owner review diff, chạy test và tự commit. Không giao cho agent tự merge.
6. Chỉ Release Owner được tạo/ghi `output/*.json`, `logging/trace.jsonl`, `logging/metadata.json` và file ZIP nộp bài.

Thứ tự ưu tiên khi tài liệu có khác biệt:

1. Quy tắc nghiệp vụ và output schema trong `README.md`.
2. Contract đã freeze trong `src/vinflow/domain/`.
3. Quyết định kỹ thuật trong `PLAN.md`.
4. Implementation của từng module.

## 1. Snapshot hiện trạng đã kiểm tra

Repo hiện là một dự án greenfield:

- Chỉ có hai commit trên `main`; chưa có source code, dependency manifest, test hoặc CI.
- `architecture.md`, `logging/metadata.json` và `logging/trace.jsonl` đang rỗng.
- `output/` chưa có JSON kết quả.
- `individual_5SoCuoiMHV_HoVaTen.md` vẫn là template. Mục 7 của template đang nói nhầm về Crossref/vector index và phải được thay bằng luồng Olist multi-agent trong từng báo cáo cá nhân.
- `data/` có đủ 9 CSV, khoảng 1.550.922 record logic. Các foreign key chính trong README không có orphan.
- Không được join `order_items` với `order_payments` rồi mới tính tổng: order có nhiều item và nhiều payment sẽ bị nhân dòng và cộng trùng.
- `geolocation` và `reviews` không tham gia output/rule hiện tại; không load hoặc join hai bảng này trong hot path.
- Toàn dataset có 775 order không item, 1 order không payment và có order vượt các array cap. Vì vậy null handling và truncation vẫn phải có test dù 50 case chính không vượt cap.

Workspace hiện có hai file untracked xuất hiện sau khi clone:

- `input/input.zip`: ZIP hợp lệ, SHA-256 `AB99D84E35C1B77949A1D241F4DCA715B4831A7259B7B069EA9AACFDC7F64567`. Archive chứa directory entry `input/`, file `input/.gitkeep` và đúng 50 case tại `input/EC_001.json` đến `input/EC_050.json`.
- `input/submission.txt`: chứa URL nộp bài K4.

Không extract ZIP trên từng branch. `InputReader` phải đọc trực tiếp ZIP trong bộ nhớ và cũng hỗ trợ directory nếu sau này 50 JSON được extract bởi Input Owner.

Phân bố 50 case đã đối chiếu trực tiếp với CSV và thứ tự ưu tiên `EC_POLICY_V2`:

| Primary issue | Số case |
| --- | ---: |
| `canceled_order_paid` | 8 |
| `unavailable_order_paid` | 6 |
| `late_delivery_seller` | 10 |
| `late_delivery_logistics` | 10 |
| `valid_split_payment` | 8 |
| `unsupported_late_claim` | 8 |

| Secondary issue | Số case |
| --- | ---: |
| `multi_item_order` | 40 |
| `multi_seller_order` | 14 |
| `split_payment` | 13 |
| `repeat_customer` | 26 |
| `multiple_categories` | 6 |

Các case smoke test đại diện:

| Case | Mục đích kiểm tra |
| --- | --- |
| `EC_001` | `unsupported_late_claim` |
| `EC_002` | `late_delivery_seller` và split payment |
| `EC_003` | `late_delivery_logistics` |
| `EC_004` | `canceled_order_paid` |
| `EC_008` | `valid_split_payment` và multi-seller |
| `EC_012` | `unavailable_order_paid`, không có item |
| `EC_029` | Có đủ cả 5 secondary issues |
| `EC_049` | Có 3 seller, chạm cap seller |

Sáu case `EC_012`, `EC_031`, `EC_033`, `EC_034`, `EC_035`, `EC_043` không có item. Đây là hard gate cho null handling.

## 2. Roster và cách gán package

Phân công chính thức cho nhóm 4 người. Nguyễn Thanh Hùng được gán vai trò Tech Lead/Release Owner; mỗi package và report có đúng một owner.

| Slot | Thành viên | MSSV | 5 số cuối | Vai trò/package | Branch |
| --- | --- | --- | --- | --- | --- |
| M1 | Nguyễn Thanh Hùng | `2A202601808` | `01808` | Tech Lead/Contract Owner/Release Owner; `T00`, `T50`, `T60R`, `R01` | `feat/t00-contracts`, `feat/t50-orchestration`, `release/final`, `docs/report-01808` |
| M2 | Phạm Danh Tuấn Dũng | `2A202601978` | `01978` | Input Owner, Data, Customer, Payment; `T10`, `T20`, `T22`, `R02` | `feat/t10-data`, `feat/t20-customer`, `feat/t22-payment`, `docs/report-01978` |
| M3 | Đinh Việt Anh | `2A202601516` | `01516` | Order/Product, Delivery; `T21`, `T23`, `R03` | `feat/t21-order-product`, `feat/t23-delivery`, `docs/report-01516` |
| M4 | Nguyễn Xuân Quân | `2A202601976` | `01976` | Policy, Verification, Architecture; `T30`, `T40`, `T60D`, `R04` | `feat/t30-policy`, `feat/t40-verifier`, `docs/architecture`, `docs/report-01976` |

File báo cáo được khóa ngay từ đầu:

| Report | Owner | File duy nhất được sửa |
| --- | --- | --- |
| `R01` | Nguyễn Thanh Hùng | `individual_01808_NguyenThanhHung.md` |
| `R02` | Phạm Danh Tuấn Dũng | `individual_01978_PhamDanhTuanDung.md` |
| `R03` | Đinh Việt Anh | `individual_01516_DinhVietAnh.md` |
| `R04` | Nguyễn Xuân Quân | `individual_01976_NguyenXuanQuan.md` |

Khi một người nhận nhiều package, thực hiện tuần tự và commit riêng từng package. Không gộp tất cả vào một commit lớn. Thứ tự cá nhân: Hùng `T00 -> T50 -> T60R`; Dũng `T10 -> T20 -> T22`; Việt Anh `T21 -> T23`; Quân `T30 -> T40 -> T60D`. Sau khi package kỹ thuật đã merge, mỗi người hoàn thành report `Rxx` của mình.

## 3. Các gate phải chốt

### G0 — Roster

- Roster, MSSV, owner package và tên file báo cáo đã được chốt tại mục 2.
- Phạm Danh Tuấn Dũng chốt cách phân phối `input/input.zip` vì file hiện chưa được Git track. Khuyến nghị commit archive 24 KB bằng một commit preparation nếu luật cuộc thi cho phép; nếu không, Dũng phân phối ngoài Git và mọi thành viên/CI phải verify đúng SHA-256 ở mục 1 trước khi test. Không branch nào được tự tạo hoặc tự extract một bản khác.

### G1 — Model-size compliance

Source phải hardcode đúng `MODEL_NAME = "gpt-4o-mini"`; API key chỉ lấy từ `.env`/environment. Tuy nhiên, trang model chính thức của OpenAI mô tả GPT-4o mini là small model và liệt kê capability, nhưng không công bố số parameter: <https://developers.openai.com/api/docs/models/gpt-4o-mini>.

Do README yêu cầu model không quá 10B và `metadata.json` phải có parameter size:

- Không ghi một con số suy đoán vào metadata.
- Trước live run, Release Owner phải có xác nhận của giảng viên rằng `gpt-4o-mini` được chấp nhận, và chốt giá trị metadata, ví dụ `"parameter_size": "not_publicly_disclosed"` nếu giảng viên đồng ý.
- Không tự đổi sang model khác; mọi thay đổi model cần người dùng/Tech Lead phê duyệt.

### G2 — Artifact path

Repo đã đặt placeholder ở `logging/trace.jsonl` và `logging/metadata.json`, nên plan dùng hai path này làm canonical. Release Owner xác nhận lại với grader trước khi nộp vì câu chữ README chỉ gọi tên file mà không ghi rõ path.

### G3 — Credentials/provider

- Mặc định dùng OpenAI API trực tiếp và environment variable `OPENAI_API_KEY`.
- Dùng một API surface duy nhất: OpenAI Responses API qua official Python SDK; không trộn Responses, Chat Completions và framework agent khác trong cùng pipeline.
- `.env` không commit; `.env.example` chỉ có tên biến, không có secret.
- Nếu dùng gateway/base URL khác, phải chốt trước `T50`; không âm thầm thêm provider abstraction ngoài scope.

G0 không chặn việc thiết kế contract. G1–G3 chặn live run/release, không chặn unit test bằng fake client.

## 4. Kiến trúc mục tiêu

```mermaid
flowchart LR
    I[InputReader: directory hoặc ZIP] --> R[OlistRepository]
    R --> C[Coordinator]
    C --> CA[Customer Agent]
    C --> OA[Order & Product Agent]
    C --> PA[Payment Agent]
    C --> DA[Delivery Agent]
    CA --> H[Typed handoffs]
    OA --> H
    PA --> H
    DA --> H
    H --> PO[Policy Agent + deterministic policy engine]
    PO --> A[Candidate assembler]
    A --> V[Verifier Agent + deterministic hard gate]
    V -->|pass| O[Atomic JSON writer]
    V -->|fail, tối đa 1 repair| C
    C -. events .-> T[Trace writer]
    V -. events .-> T
```

Nguyên tắc:

- CSV/tool result là nguồn sự thật. Nội dung complaint chỉ xác định case/order; không được dùng để tạo sự kiện không có trong CSV.
- Chỉ gửi slice dữ liệu của một case cho model, không gửi toàn bộ CSV.
- Customer, Order/Product, Payment và Delivery có model call riêng với structured output và trả typed handoff.
- Tiền, timestamp variance, join, policy priority, array limit và evidence validation phải được tính lại bằng code xác định. Không tin phép tính của LLM.
- Policy Agent có model call riêng; deterministic policy engine đối chiếu quyết định. Với factual mismatch, gửi canonical diff làm feedback cho attempt thứ hai; nếu vẫn mismatch thì bỏ field sai, dùng canonical result và ghi event `canonical_override`. Không bao giờ ghi giá trị trái CSV/policy.
- Verifier có thể dùng model để review semantic, nhưng chỉ deterministic verifier có quyền pass/fail cuối cùng.
- Domain agents chạy song song trong một case. Các case mặc định chạy theo thứ tự `EC_001`…`EC_050` để trace và lỗi dễ tái hiện. Chỉ thêm cross-case concurrency sau khi bản tuần tự pass 50/50.
- Tối đa 2 lần gọi tổng cộng cho một agent. Attempt thứ hai dùng cho transport/schema error hoặc factual mismatch có feedback; persistent factual mismatch được canonical override, còn persistent transport/schema failure làm case fail. Candidate chỉ được repair tối đa 1 vòng để tránh loop vô hạn.

## 5. Cây thư mục và ownership

Tên file dưới đây là contract về ownership. Package khác không được sửa dù thay đổi có vẻ nhỏ.

```text
.
├── PLAN.md                              # Nguyễn Thanh Hùng/Plan Owner duy nhất
├── README.md                            # read-only
├── architecture.md                      # T60D, một Documentation Owner duy nhất
├── individual_<...>.md                  # R01…R04, tên file khóa tại mục 2
├── pyproject.toml                       # T00
├── .gitignore                           # T00
├── .env.example                         # T00
├── data/                                # read-only
├── input/                               # read-only; T10 chỉ đọc
├── output/                              # T60R/Release Owner duy nhất publish
├── logging/                             # T60R/Release Owner tạo final artifacts
├── src/vinflow/
│   ├── __init__.py                      # T00
│   ├── config.py                        # T00
│   ├── domain/                          # T00; freeze trước parallel work
│   │   ├── case.py
│   │   ├── handoffs.py
│   │   ├── output.py
│   │   ├── agents.py
│   │   ├── repository.py
│   │   └── trace.py
│   ├── io/
│   │   └── input_reader.py              # T10
│   ├── data/
│   │   └── olist_repository.py          # T10
│   ├── agents/
│   │   ├── customer_agent.py            # T20
│   │   ├── order_product_agent.py       # T21
│   │   ├── payment_agent.py             # T22
│   │   ├── delivery_agent.py            # T23
│   │   ├── policy_agent.py              # T30
│   │   └── verifier_agent.py            # T40
│   ├── policy/
│   │   └── ec_policy_v2.py              # T30
│   ├── validation/
│   │   ├── output_verifier.py           # T40
│   │   └── evidence_verifier.py         # T40
│   ├── llm/
│   │   └── openai_client.py             # T50
│   ├── orchestration/
│   │   ├── coordinator.py               # T50
│   │   └── runner.py                    # T50
│   ├── observability/
│   │   ├── trace_writer.py              # T50
│   │   └── metadata_writer.py           # T50
│   └── cli.py                            # T50
├── scripts/
│   ├── validate_submission.py           # T40
│   └── package_submission.py            # T60R
└── tests/
    ├── conftest.py                       # T00
    ├── contract/                         # T00
    ├── io/ và data/                      # T10
    ├── agents/test_customer_agent.py     # T20
    ├── agents/test_order_product_agent.py# T21
    ├── agents/test_payment_agent.py      # T22
    ├── agents/test_delivery_agent.py     # T23
    ├── policy/                           # T30
    ├── validation/                       # T40
    └── integration/                      # T50
```

Quy tắc bổ sung:

- `__init__.py` được T00 tạo sẵn và không dùng barrel export; các package khác không cần sửa chúng.
- Prompt của agent nằm trong chính file agent tương ứng để không tạo một `prompts.py` dùng chung gây conflict.
- Chỉ T00 sửa dependency/config. Package khác cần dependency mới phải gửi yêu cầu cho T00.
- Mỗi thành viên copy template thành `individual_<5SoCuoiMSSV>_<HoVaTen>.md` và chỉ sửa file của mình. Không hai người cùng sửa template gốc.
- Không chạy formatter toàn repo trên branch cá nhân. Chỉ format file thuộc ownership; Tech Lead chạy format toàn repo một lần sau khi merge.

## 6. Contract phải freeze trong T00

T00 định nghĩa Pydantic model hoặc dataclass typed tương đương cho:

- `CaseInput`
- `OrderRecord`, `ItemRecord`, `PaymentRecord`, `CustomerRecord`, `ProductRecord`, `SellerRecord`
- `CustomerHandoff`
- `OrderProductHandoff`
- `PaymentHandoff`
- `DeliveryHandoff`
- `PolicyDecision`
- `CaseOutput` đúng schema README
- `VerificationIssue`, `VerificationReport`
- `TraceEvent`
- `RunMetadata`
- `RepositoryProtocol`
- `LLMClientProtocol`
- `CustomerAgentProtocol`, `OrderProductAgentProtocol`, `PaymentAgentProtocol`, `DeliveryAgentProtocol`
- `PolicyAgentProtocol`, `VerifierAgentProtocol`, `TraceWriterProtocol`, `CoordinatorProtocol`

Mỗi handoff bắt buộc có `case_id`, `claimed_order_id`, dữ liệu domain, `source_refs`, `warnings` và không chứa field ngoài domain của agent. Schema dùng `extra="forbid"`.

### RepositoryProtocol tối thiểu

```text
get_order(order_id)
get_items(order_id)
get_payments(order_id)
get_customer(customer_id)
get_customer_orders(customer_unique_id)
get_products(product_ids)
get_sellers(seller_ids)
evidence_exists(evidence_id)
```

Collection trả về phải giữ thứ tự nguồn bằng `_source_row`; caller không dựa vào thứ tự hash/set.

### Agent API tối thiểu

Tất cả agent API là `async`, nhận dependency qua tham số/constructor thay vì tự tạo repository hoặc OpenAI client. T00 khóa chính xác các signature sau; implementation không được tự đổi tên `run/analyze/investigate`:

```text
CustomerAgent.investigate(case, repository, llm) -> CustomerHandoff
OrderProductAgent.investigate(case, repository, llm) -> OrderProductHandoff
PaymentAgent.investigate(case, repository, llm) -> PaymentHandoff
DeliveryAgent.investigate(case, repository, llm) -> DeliveryHandoff
PolicyAgent.decide(case, customer, order_product, payment, delivery, llm) -> PolicyDecision
VerifierAgent.verify(case, candidate, repository, llm) -> VerificationReport
Coordinator.run_case(case, repository, llm, trace_writer) -> CaseOutput
LLMClient.parse(agent_name, system_prompt, payload, response_model) -> typed response
TraceWriter.emit(event) -> None
```

`Coordinator` là nơi duy nhất gọi nhiều agent; domain/policy/verifier agent không import lẫn nhau.

### Quyết định output cần thống nhất

- Dùng `Decimal` khi cộng tiền; chỉ đổi sang JSON number sau khi `quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)`. Không cộng bằng binary float.
- Số giờ được tính từ tổng giây rồi quantize 2 chữ số bằng cùng `ROUND_HALF_UP`; tie dương/âm làm tròn xa 0 (`118.415 -> 118.42`, `-118.415 -> -118.42`).
- Timestamp giữ nguyên chuỗi CSV trong output; chỉ parse bản sao để tính variance. Không đổi timezone và không tự sửa anomaly của dữ liệu.
- `delivery_variance_hours = delivered - estimated` theo tổng giây/3600, làm tròn 2 chữ số.
- Với mỗi seller, lấy `shipping_limit_date` sớm nhất của seller đó; `handoff_variance_hours = carrier_handoff - earliest_limit`.
- Nếu order không có item: `item_total_brl=0.0`, `freight_total_brl=0.0`; `expected_total_brl`, `difference_brl`, `reconciled` là `null`; item/seller/product/category/seller-handoff arrays rỗng.
- Nếu có item nhưng thiếu carrier timestamp: vẫn có một `seller_handoff_analysis` cho mỗi seller; giữ `shipping_limit_at`, đặt `handoff_variance_hours=null`, `late_handoff=false`, và `late_handoff_seller_ids=[]`. Nếu carrier có nhưng delivered thiếu, vẫn tính handoff variance; `delivery_variance_hours` là null.
- Mọi pandas `NaN`/`NaT` phải thành JSON `null`; tuyệt đối không ghi token `NaN`.
- `category_names` dùng giá trị gốc `product_category_name`, không tự dịch sang tiếng Anh; bỏ null và unique theo lần xuất hiện đầu.
- `payment_types`, `product_ids`, `seller_ids`, category và related order dùng stable unique theo lần xuất hiện đầu.
- Item sort theo `order_item_id`; payment sort theo `payment_sequential`; seller/product/category lấy lần xuất hiện đầu sau khi item đã sort; truncate chỉ thực hiện sau sort và deduplicate.
- `related_order_ids` loại claimed order và lấy tối đa 5 theo thứ tự nguồn.
- `affected_entities.order_ids` luôn chỉ chứa claimed order; historical orders chỉ được xuất hiện trong `customer_context.related_order_ids`. Product context cũng chỉ lấy từ item của claimed order.
- `affected_entities.seller_ids` gồm tất cả seller của claimed order (sau stable deduplicate/cap); `seller:*` trong evidence chỉ gồm seller thực sự chịu trách nhiệm.
- `affected_entities.item_ids`/`payment_ids` có dạng `<order_id>:<sequence>`; evidence tương ứng mới có prefix `item:`/`payment:`.
- Tính toán luôn dùng toàn bộ row. Chỉ array trình bày bị giới hạn bằng stable-first-N theo cap README; không tính tiền trên phần đã truncate.
- `case_status = action_required` khi refund lớn hơn 0, ngược lại là `no_action`.
- `confidence = 1.0` cho candidate thỏa đầy đủ rule và pass deterministic verifier. Nếu không đủ dữ liệu để kết luận, fail case; không tự giảm confidence rồi vẫn ghi output.
- JSON ghi UTF-8, `ensure_ascii=false`, indent 2, key order theo schema và newline cuối file.

### Policy/action contract

Áp rule primary đúng thứ tự trong README, dừng tại rule đầu tiên match. Mỗi primary map đúng một root cause code đã cho.

Action được tạo theo thứ tự:

1. Main action của primary.
2. `review_seller_handoff` hoặc `review_carrier_delay` cho late primary tương ứng.
3. `verify_refund_completion` nếu `case_status=action_required`.
4. `coordinate_multi_seller_case` nếu có `multi_seller_order`.
5. `verify_payment_allocation` nếu có `split_payment`, trừ primary `valid_split_payment`.

Evidence theo thứ tự: order, item rows, payment rows, seller chịu trách nhiệm nếu có, policy root cause. Item/payment evidence lấy từ affected arrays đã cap, nên tổng tối đa hiện tại là `1 + 5 + 5 + 3 + 1 = 15`; luôn reserve order, responsible seller và policy, không truncate mù làm rơi evidence bắt buộc. Không thêm seller evidence chỉ vì seller xuất hiện trong order.

## 7. Work package chi tiết

### T00 — Bootstrap, config và contract freeze

**Phụ thuộc:** không. **Owner:** Nguyễn Thanh Hùng (M1). **Phải merge đầu tiên.**

Phạm vi:

- Tạo package Python, `pyproject.toml`, `.gitignore`, `.env.example`.
- Hardcode `MODEL_NAME = "gpt-4o-mini"` trong `config.py`; không cho `.env` override model.
- Tạo toàn bộ domain contract/protocol ở mục 6 và các `__init__.py` rỗng cần thiết.
- Tạo fake LLM/repository fixture dùng chung trong `tests/contract/` nếu cần.
- Pin Python/dependency phiên bản có thể tái lập; tối thiểu gồm OpenAI SDK, Pydantic, pandas, pytest và formatter/linter đã chọn.

Không làm business logic, agent hoặc orchestration.

Acceptance:

- Import toàn bộ contract thành công trên môi trường sạch.
- Pydantic từ chối extra field, sai enum, confidence ngoài `[0,1]` và array vượt cap ở `CaseOutput`. Canonical handoff được phép giữ toàn bộ row để tính đúng trước khi presentation arrays bị cap.
- Round-trip sample output trong README qua schema không mất dữ liệu.
- `.env`, key, output ZIP, cache và temporary trace nằm trong `.gitignore`; không ignore 50 output JSON theo cách làm chúng biến mất khỏi release commit nếu nhóm muốn commit artifact.
- Commit đề xuất: `chore: bootstrap project and freeze domain contracts`.

### T10 — InputReader và OlistRepository

**Phụ thuộc:** T00. **Owner:** Phạm Danh Tuấn Dũng (M2).

Phạm vi:

- Đọc input từ directory hoặc `input/input.zip` mà không extract; trong ZIP chấp nhận case entry ở root hoặc dưới đúng một prefix `input/`, bỏ qua duy nhất directory entry và `.gitkeep` đã biết; validate đúng tên file, `case_id`, order ID, policy version và duplicate basename.
- Reject absolute path, `..`, backslash/path traversal, nested prefix khác và mọi file lạ. Không extract entry ra filesystem.
- Load/index một lần các bảng orders, customers, items, payments, products, sellers.
- Không load reviews/geolocation trong hot path; không join item với payment.
- Implement `RepositoryProtocol`, stable source ordering và `evidence_exists` cho đúng 5 định dạng evidence.
- Fail fast nếu thiếu column, duplicate primary key hoặc claimed order không tồn tại.

Acceptance:

- Audit current ZIP (có prefix `input/` và `input/.gitkeep`) trả đúng 50 case/50 order duy nhất và hash ở mục 1.
- Các FK/slice trả đúng; không tăng row count do many-to-many join.
- Repository có test order không item, order không payment, multi-item + multi-payment và category null.
- Commit đề xuất: `feat: add validated input reader and Olist repository`.

### T20 — Customer Agent

**Phụ thuộc:** T00; dùng fake repository trước khi T10 merge. **Owner:** Phạm Danh Tuấn Dũng (M2).

Phạm vi:

- Tra `customer_id -> customer_unique_id`.
- Lấy order history theo `customer_unique_id`, loại claimed order, stable-first-5.
- Tạo `CustomerHandoff` qua model structured output và đối chiếu lại với repository facts.
- Không đưa history order vào `affected_entities`.

Acceptance:

- Test first-time/repeat customer, cap 5, stable order, sai model output và missing customer.
- Kết quả thật nhận diện 26/50 case có `repeat_customer`.
- Commit đề xuất: `feat: implement customer investigation agent`.

### T21 — Order & Product Agent

**Phụ thuộc:** T00; dùng fake repository trước khi T10 merge. **Owner:** Đinh Việt Anh (M3).

Phạm vi:

- Lấy order, item, seller, product và raw category.
- Dựng item IDs, stable unique seller/product/category và các secondary fact liên quan.
- Tạo `OrderProductHandoff` qua structured output, rồi đối chiếu với canonical facts.
- Không xử lý payment, delivery variance hoặc policy.

Acceptance:

- Test multi-item, multi-seller, repeated product, null category, no-item và array cap.
- Với 6 unavailable/no-item case, mọi array domain nêu trong README đều rỗng.
- Kết quả thật nhận diện 40 multi-item, 14 multi-seller, 6 multiple-category.
- Commit đề xuất: `feat: implement order and product agent`.

### T22 — Payment Agent

**Phụ thuộc:** T00; dùng fake repository trước khi T10 merge. **Owner:** Phạm Danh Tuấn Dũng (M2).

Phạm vi:

- Sum item, freight và từng payment độc lập bằng `Decimal`.
- Tính `expected_total_brl`, `difference_brl`, `reconciled` với tolerance 0.10 BRL.
- Giữ payment row/source order, dựng payment IDs và stable unique payment types.
- Tạo `PaymentHandoff`; model không được là nguồn của phép cộng.

Acceptance:

- Test đúng hai biên `difference=0.10` và `difference=0.11`, split cùng/khác payment type, no-item và no-payment.
- No-item vẫn giữ payment total nhưng ba field bắt buộc là null.
- Kết quả thật nhận diện 13 split-payment case.
- Commit đề xuất: `feat: implement payment reconciliation agent`.

### T23 — Delivery Agent

**Phụ thuộc:** T00; dùng fake repository trước khi T10 merge. **Owner:** Đinh Việt Anh (M3).

Phạm vi:

- Tính delivery variance từ customer-delivered và estimated timestamp.
- Group item theo seller; dùng shipping limit sớm nhất mỗi seller để tính handoff variance.
- Late seller khi carrier timestamp muộn hơn ít nhất một seller limit; nếu delivery late mà không seller nào late thì logistics.
- Giữ timestamp gốc trong output, null-safe cho canceled/unavailable.

Acceptance:

- Test seller-late, logistics-late, đúng estimate, nhiều item cùng seller có limit khác nhau, missing carrier/delivered và no-item; fixture canceled có item nhưng thiếu carrier phải khớp null contract ở mục 6.
- Test rounding tie dương/âm; `EC_005` là regression case cho delivery variance có tie ở chữ số thứ ba.
- Kết quả thật phân biệt đúng 10 late-seller và 10 late-logistics.
- Commit đề xuất: `feat: implement delivery investigation agent`.

### T30 — Policy Agent và EC_POLICY_V2

**Phụ thuộc:** T00; phát triển bằng handoff fixtures. **Owner:** Nguyễn Xuân Quân (M4).

Phạm vi:

- Implement pure deterministic function áp 6 primary rule đúng priority.
- Tạo 5 secondary issue đúng thứ tự cố định.
- Map root cause, responsible party, refund và actions theo mục 6.
- Policy Agent nhận typed handoffs, gọi model bằng structured output, rồi so sánh với pure function.
- Không đọc CSV trực tiếp và không sửa handoff.

Acceptance:

- Parametrized test cho cả 6 primary, đặc biệt priority canceled/unavailable trước late/split.
- Test thứ tự secondary/actions, max 5 action, responsible seller chỉ gồm seller giao muộn.
- Test refund: full payment, total freight và zero.
- Ma trận thật có distribution `8/6/10/10/8/8` như mục 1.
- Commit đề xuất: `feat: implement EC_POLICY_V2 policy agent`.

### T40 — Verifier Agent và submission validator

**Phụ thuộc:** T00; phát triển bằng candidate fixtures. **Owner:** Nguyễn Xuân Quân (M4).

Phạm vi:

- Recompute tiền, variance, primary/secondary, root cause, responsibility, refund và action từ canonical repository data.
- Validate schema, null handling, enum, round 2 số, stable order, cap, filename/case ID và đúng 50 file.
- Parse mọi evidence ID; xác nhận tồn tại trong CSV/policy và đúng case.
- Từ chối `NaN`, `Infinity`, extra field, history order trong affected entities và evidence false positive.
- `scripts/validate_submission.py` chạy offline, exit non-zero khi có lỗi và in lỗi theo JSON Pointer/path.
- Verifier Agent trả typed findings; deterministic verifier mới là hard gate.

Acceptance:

- Mutation tests/fixtures cho từng nhóm lỗi chấm điểm và mọi hard gate biết trước.
- Test synthetic vượt cap từ full dataset; test 6 unavailable/no-item case.
- Validator chỉ pass khi directory có đúng `EC_001.json`…`EC_050.json`; có thể bỏ qua duy nhất tracked `output/.gitkeep` trong workspace. Khi validate ZIP, không được bỏ qua gì: archive phải có đúng 50 JSON và không có file lạ/prefix.
- Commit đề xuất: `feat: add deterministic output and evidence verifier`.

### T50 — OpenAI client, coordinator, trace và CLI

**Phụ thuộc:** T00; integration thật sau T10–T40. **Owner:** Nguyễn Thanh Hùng (M1).

Phạm vi:

- Một wrapper OpenAI duy nhất dùng `MODEL_NAME` từ config, structured output, timeout, retry/backoff và usage capture.
- Coordinator dispatch bốn domain agents song song, handoff sang policy, assemble candidate, gọi verifier và tối đa một repair. Factual mismatch dùng retry/`canonical_override` đúng contract mục 4; mọi override phải vào trace.
- Không để agent ghi file trực tiếp. Runner ghi toàn bộ run vào sibling staging directory theo `run_id`; chỉ sau khi staging có đủ 50 case và validator pass mới swap/publish cả directory `output/`. Nếu run fail, bộ output trước đó không thay đổi; publish lỗi phải restore backup. Không publish atomic theo từng file vì sẽ trộn hai run.
- CLI tối thiểu: `validate-input`, `run`, `validate-output`. Lệnh `run` nhận cả `--trace` và `--metadata`; metadata writer lấy runtime/model/usage/status từ chính run, ghi atomically và dùng cùng `run_id` với trace.
- Trace writer overwrite trace khi bắt đầu run mới, flush từng event, sequence tăng đơn điệu và không lộ secret/full prompt.
- Mọi event từ agent chạy song song đi qua một single-writer queue/lock để JSONL không xen byte và `seq` không trùng.

Trace tối thiểu gồm:

```text
schema_version, run_id, seq, timestamp_utc, case_id, event_type,
agent, model, status, attempt, latency_ms, provider_response_id,
token_usage, source_refs, handoff_or_finding, error
```

Event lifecycle tối thiểu:

```text
run_started -> case_started -> agent_started/agent_completed -> handoff
-> policy_decided -> verification_passed|verification_failed
-> repair_started (nếu có) -> case_written -> case_completed -> run_completed
```

Acceptance:

- Integration test dùng fake LLM xác nhận fan-out, handoff, retry, repair limit, fail-closed và atomic output.
- Test factual mismatch: attempt thứ hai nhận diff; persistent mismatch tạo `canonical_override` và candidate cuối khớp deterministic facts.
- Trace JSONL parse được từng dòng, không append run cũ, không có API key và phản ánh call/handoff thật.
- Một agent/schema fail thì case không được ghi output.
- Run fail ở case giữa không làm thay đổi output run trước; publish/swap failure khôi phục backup.
- Metadata schema test xác nhận cùng `run_id`, source SHA, input hash, model và aggregate usage với trace.
- Dry run 8 case đại diện ở mục 1 pass trước live run 50 case.
- Commit đề xuất: `feat: orchestrate agents with traceable handoffs`.

### T60D — Architecture

**Phụ thuộc:** T00–T50 đã merge. **Owner:** Nguyễn Xuân Quân (M4), Documentation Owner duy nhất.

Phạm vi và acceptance:

- Chỉ Nguyễn Xuân Quân sửa `architecture.md`; Nguyễn Thanh Hùng review qua PR, không push vào cùng branch/file.
- Tài liệu có sơ đồ agent, vai trò, quyền truy cập data, API/model, typed handoff, deterministic cross-check, retry/canonical override, verifier gate, staging publish và trace lifecycle.
- Tài liệu khớp tên class/path/event thực tế sau T50; không mô tả kiến trúc dự kiến như thể đã chạy.
- Commit đề xuất: `docs: document multi-agent architecture`.

### T60R — Live run, metadata và release

**Phụ thuộc:** T00–T50 và T60D đã merge, test xanh, G0–G3 đã chốt. **Owner:** Nguyễn Thanh Hùng (M1), Release Owner duy nhất.

Phạm vi:

- Chạy full test, rồi live run đúng 50 case bằng `gpt-4o-mini`.
- CLI/metadata writer tạo `logging/metadata.json` từ thông tin run thật, không điền tay số liệu giả.
- Validate staged output trước khi publish; chỉ publish nguyên bộ 50/50, không trộn với run cũ.
- Validate output/trace/metadata offline, tạo ZIP chỉ chứa 50 JSON ở root archive.
- Xác nhận đủ report `R01`–`R04` đã merge; Release Owner không sửa nội dung report của người khác.

Metadata tối thiểu:

```text
run_id, created_at_utc, source_git_commit, input_sha256, case_count,
provider, requested_model, returned_model, parameter_size,
framework, openai_sdk_version, python_version, os,
temperature, timeout_seconds, max_attempts,
agent_names, success_count, failure_count, token_usage, duration_seconds
```

Acceptance:

- 50/50 case pass deterministic verifier; không có warning chưa xử lý.
- `logging/trace.jsonl` là run mới nhất và có `run_completed` cùng `run_id` với metadata.
- Model trong source, trace và metadata thống nhất là `gpt-4o-mini` (returned snapshot có thể được ghi riêng).
- Source commit trong metadata tồn tại và chứa toàn bộ source/tests dùng để run.
- ZIP có đúng 50 entry `EC_001.json`…`EC_050.json`, không có folder prefix, `.gitkeep`, log, source, `.env` hoặc file lạ.
- Artifact commit nếu cần: `chore: add verified final run artifacts`.

### R01–R04 — Báo cáo cá nhân

**Phụ thuộc:** package của thành viên đã merge và có bằng chứng test/run. **Owner/file:** khóa tại bảng report ở mục 2.

Mỗi thành viên:

- Tạo branch `docs/report-<5SoCuoiMSSV>` và copy template thành `individual_<5SoCuoiMSSV>_<HoVaTen>.md`.
- Chỉ ghi contribution thực tế, file/hàm mình sở hữu, test command/result và một quyết định/lỗi mình thật sự xử lý.
- Thay toàn bộ mục 7 sai ngữ cảnh Crossref/vector index bằng luồng Olist → domain handoffs → policy → verifier → output/trace.
- Không sửa template gốc hoặc report của thành viên khác; commit đề xuất: `docs: add individual report for <5SoCuoiMSSV>`.

## 8. Thứ tự branch, review và merge

1. Nguyễn Thanh Hùng tạo `feat/t00-contracts`, hoàn thành T00, mở review và merge.
2. Ghi lại SHA contract-freeze. Mọi branch T10–T40 được tạo từ cùng SHA này.
3. T10, T20, T21, T22, T23, T30, T40 phát triển song song bằng protocol/fixture. Không chờ implementation của nhau để bắt đầu.
4. Merge T10 trước, sau đó T20–T23 theo bất kỳ thứ tự nào; chạy toàn test sau mỗi merge.
5. Merge T30, rồi T40.
6. Nguyễn Thanh Hùng tạo/rebase T50 trên main đã có T10–T40, chạy integration test và merge.
7. Nguyễn Xuân Quân hoàn thành/merge T60D; mỗi thành viên hoàn thành đúng branch R01–R04 sau khi contribution của mình đã merge.
8. Nguyễn Thanh Hùng chỉ bắt đầu T60R trên main sạch, test xanh, T60D/R01–R04 đã merge và sau khi G0–G3 được chốt.

Quy tắc Git chống conflict:

- Một branch chỉ chứa một package; dùng commit nhỏ và `git add <đường-dẫn-sở-hữu>`, không dùng `git add .`.
- Trước commit, `git diff --name-only` không được có file ngoài ownership.
- Không sửa `README.md`, `PLAN.md`, `data/**`, `input/input.zip`, file report của người khác, output hoặc logging trên feature branch. Ngoại lệ duy nhất với input là commit preparation do Input Owner thực hiện sau quyết định G0.
- Không chạy format/import-sort toàn repo trên branch cá nhân.
- Contract change phải thành commit riêng của T00 owner, được merge trước; branch phụ thuộc rebase sau đó.
- Review theo contract và acceptance criteria, không review chỉ bằng việc “code chạy”.
- Generated output không chia theo case cho nhiều người; chỉ một release run tạo toàn bộ để tránh khác model/config/run ID.

## 9. Test plan và quality gates

### Unit/contract gate

- 6 primary rules và priority.
- 5 secondary issues và thứ tự.
- Action ordering/condition.
- Money Decimal, round 2, tolerance 0.10/0.11.
- Delivery/handoff variance và earliest shipping limit theo seller.
- Null/no-item/no-payment/missing timestamp.
- Stable unique và mọi array cap.
- Evidence format, existence và case ownership.
- Structured output extra-field rejection.

### Integration gate

- Dùng fake LLM để không cần key trong CI.
- Chạy 8 case thật đại diện nếu `input/input.zip` có mặt; nếu không, dùng fixture đã anonymize theo contract.
- Inject timeout, malformed JSON, hallucinated ID, sai phép tính, policy mismatch và verifier failure.
- Xác nhận retry hữu hạn, repair tối đa 1 và không có partial output.

### Release gate

Lệnh chính thức sẽ do T00/T50 chốt trong CLI, nhưng interface mục tiêu là:

```powershell
python -m pip install -e ".[dev]"
python -m pytest
python -m vinflow.cli validate-input --input input/input.zip
python -m vinflow.cli run --input input/input.zip --output output --trace logging/trace.jsonl --metadata logging/metadata.json
python scripts/validate_submission.py --input input/input.zip --output output
python scripts/package_submission.py --output output --archive submission.zip
```

Sau package, validator phải mở lại ZIP và kiểm manifest/JSON thay vì chỉ tin command exit code.

## 10. Definition of Done toàn dự án

- [ ] G0–G3 đã chốt, input được phân phối/verify hash và có owner rõ ràng.
- [ ] Contract freeze đã merge; không còn thay đổi schema ngầm.
- [ ] Domain agents có model call riêng, typed handoff và deterministic cross-check.
- [ ] Pure policy engine và deterministic verifier cover toàn bộ rule/cap/null/evidence.
- [ ] Unit + integration test xanh trên source commit dùng cho live run.
- [ ] 50 output đúng tên, schema, thứ tự, round, null và evidence; validator pass 50/50.
- [ ] Trace là run thật mới nhất, có đầy đủ agent/handoff/verification, không chứa secret.
- [ ] Metadata phản ánh đúng model/runtime/source SHA/input hash; không bịa parameter count.
- [ ] `architecture.md` hoàn chỉnh và khớp code.
- [ ] T60D và các branch R01–R04 đã merge; mỗi thành viên có report đúng tên ở mục 2, đúng contribution thực tế và đã sửa mục 7 sai ngữ cảnh.
- [ ] ZIP chỉ có 50 JSON output và đã được mở lại để kiểm.
- [ ] Toàn bộ source đã commit trước khi nộp ZIP.

## 11. Prompt mẫu cho coding agent của từng thành viên

Thay `<TASK_ID>` và `<CONTRACT_SHA>`; không đưa nhiều package vào cùng một lượt prompt.

```text
Bạn đang làm package <TASK_ID> trong repo này bằng GPT-4o mini.

1. Đọc toàn bộ README.md và PLAN.md.
2. Xác nhận branch hiện tại được tạo từ contract-freeze commit <CONTRACT_SHA>.
3. Chỉ implement phạm vi, file ownership và acceptance criteria của <TASK_ID>.
4. Chỉ sửa đúng file được PLAN gán cho <TASK_ID>. PLAN.md, README.md và data luôn
   read-only; pyproject/contract chỉ T00 được sửa; output/logging chỉ T60R được ghi;
   mỗi report chỉ Rxx tương ứng được sửa. Không chạy formatter toàn repo.
5. Dùng contract hiện có; không tạo schema cạnh tranh. Nếu contract thiếu hoặc mâu
   thuẫn, dừng phần bị chặn và báo chính xác field/signature cần Contract Owner sửa.
6. Thêm test trong đúng thư mục ownership. Dùng fake LLM cho unit/integration test;
   không gọi API thật và không đọc/ghi secret.
7. Chạy test liên quan và báo lại: file đã đổi, test command/result, assumption còn lại,
   rủi ro và commit message đề xuất. Không tự merge.
```

Human owner phải kiểm tra `git diff`, test output và phạm vi file trước khi commit. Coding agent báo “done” không thay thế review.

## 12. Những việc cố ý ngoài scope

- Không dùng reviews/geolocation để suy diễn giao sai, giao thiếu hoặc tracking checkpoint vì dataset và policy không hỗ trợ.
- Không dựng UI, database, vector store hoặc service deployment.
- Không chia 50 case cho 50 prompt thủ công; một pipeline duy nhất phải xử lý được toàn bộ.
- Không tự tạo refund ledger, transaction ID hoặc evidence không có trong CSV.
- Không tối ưu concurrency/cost trước khi pipeline tuần tự pass 50/50.
- Không sửa anomaly timestamp trong dữ liệu gốc; tính đúng theo giá trị CSV như README yêu cầu.
