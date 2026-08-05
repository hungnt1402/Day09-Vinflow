# Member Role Report — Day 9: Multi Agent A2A

## 1. Thông tin cá nhân

| Thông tin       | Nội dung                                    |
| --------------- | ------------------------------------------- |
| Họ và tên       | Nguyễn Xuân Quân                            |
| MSSV            | 2A202601976                                 |
| Khóa/Lớp       | K4                                          |
| Vai trò chính   | Policy, Verification, Architecture (M4)     |
| Ngày hoàn thành | 2026-08-05                                  |

## 2. Vai trò và phạm vi công việc

### Phần việc sở hữu

| Module/deliverable | File/hàm phụ trách | Input nhận vào | Output bàn giao | Trạng thái |
| --- | --- | --- | --- | --- |
| T30 — EC_POLICY_V2 Engine | `src/vinflow/policy/ec_policy_v2.py` | 4 typed handoffs (Customer, OrderProduct, Payment, Delivery) | `PolicyDecisionResult` (primary/secondary issues, refund, actions, evidence) | Hoàn thành |
| T30 — Policy Agent | `src/vinflow/agents/policy_agent.py` | 4 typed handoffs + LLMClient | `PolicyAgentResult` (canonical decision + LLM cross-check source) | Hoàn thành |
| T40 — Output Verifier | `src/vinflow/validation/output_verifier.py` | Candidate JSON output dict | `VerificationReport` (pass/fail + issues list) | Hoàn thành |
| T40 — Evidence Verifier | `src/vinflow/validation/evidence_verifier.py` | Evidence ID strings + CSV existence sets | `EvidenceVerificationResult` (valid/invalid counts + issues) | Hoàn thành |
| T40 — Verifier Agent | `src/vinflow/agents/verifier_agent.py` | Candidate output + repository data + LLMClient | `VerifierAgentResult` (deterministic hard gate + LLM advisory) | Hoàn thành |
| T40 — Submission Validator | `scripts/validate_submission.py` | `--output` directory path | Exit code 0 (pass) hoặc 1 (fail) + error log | Hoàn thành |
| T60D — Architecture Doc | `architecture.md` | Code thực tế sau T00–T50 merge | Tài liệu kiến trúc multi-agent | Chưa hoàn thành (chờ T50) |

### Việc hỗ trợ ngoài phạm vi chính

| Hoạt động | Thành viên/module được hỗ trợ | Kết quả |
| --- | --- | --- |
| Review policy rules cho toàn pipeline | Coordinator (T50, Hùng) | Bảng mapping 6 primary → root cause, refund, actions đã verify đúng README |

## 3. Kết quả theo vai trò

| Nhiệm vụ đã thực hiện | File/hàm/artifact liên quan | Kết quả bàn giao | Cách xác minh |
| --- | --- | --- | --- |
| Implement pure deterministic policy engine | `ec_policy_v2.py`: `evaluate()`, `determine_primary_issue()`, `determine_secondary_issues()`, `calculate_refund()`, `determine_resolution_actions()`, `build_evidence_ids()` | Canonical ground truth cho toàn bộ 6 primary rules, 5 secondary issues, refund, actions, evidence | `PYTHONPATH=src pytest tests/policy/ -v` → 32 passed |
| Implement Policy Agent với LLM cross-check | `policy_agent.py`: `PolicyAgent.decide()` | LLM structured output + canonical override khi mismatch (max 2 attempts) | `PYTHONPATH=src pytest tests/agents/test_policy_agent.py -v` → 7 passed |
| Implement deterministic output verifier | `output_verifier.py`: `verify_case_output()`, `verify_output_directory()` | Hard gate: schema, caps, NaN, precision, enum, status-refund consistency | `PYTHONPATH=src pytest tests/validation/ -v` → 20 passed |
| Implement evidence ID verifier | `evidence_verifier.py`: `parse_evidence_id()`, `verify_evidence_ids()` | 5 format patterns validated, CSV existence check, case ownership | Tested via `test_verifiers.py` |
| Implement offline submission validator | `scripts/validate_submission.py` | CLI tool: exit 0/1, validates directory + ZIP | `python scripts/validate_submission.py --output output/` |

Output cụ thể: Toàn bộ test suite **59/59 passed** trong 0.03s, covering tất cả policy rules và verification checks.

## 4. Giải thích phần kỹ thuật đã thực hiện

### Vấn đề cần giải quyết

Policy engine và verifier là hai module quyết định **tính chính xác** của toàn pipeline. Policy engine áp dụng quy tắc nghiệp vụ EC_POLICY_V2 để xác định primary issue, secondary issues, refund, actions và evidence cho mỗi case. Verifier là hard gate cuối cùng đảm bảo output JSON không vi phạm schema, caps, precision hoặc business logic trước khi ghi file.

### Cách triển khai

**Policy Engine (`ec_policy_v2.py`):**
- Pure deterministic function, không có LLM call hay I/O.
- 6 primary rules áp theo strict priority order (canceled > unavailable > late_seller > late_logistics > valid_split > unsupported). Dừng tại rule đầu tiên match.
- 5 secondary issues luôn được đánh giá và trả về theo thứ tự cố định của README.
- Mọi phép tính tiền sử dụng `Decimal` với `ROUND_HALF_UP` để tránh lỗi floating-point.
- Actions được build theo 5 bước cố định với điều kiện rõ ràng (ví dụ: `verify_payment_allocation` KHÔNG được thêm khi primary là `valid_split_payment`).

**Policy Agent (`policy_agent.py`):**
- Gọi canonical engine trước (ground truth), sau đó gọi LLM bằng structured output.
- So sánh LLM output vs canonical: nếu match → dùng canonical. Nếu mismatch → retry 1 lần với diff feedback. Nếu vẫn mismatch → canonical override + emit trace event.
- Canonical luôn thắng LLM — đảm bảo không bao giờ ghi giá trị trái CSV/policy.

**Verifier (`output_verifier.py` + `evidence_verifier.py`):**
- Walk toàn bộ JSON tree để phát hiện NaN/Infinity tokens.
- Validate tất cả enum values, array caps (5 order, 3 seller, 20 evidence,...), precision 2 decimal, timestamp format `YYYY-MM-DD HH:MM:SS`.
- Kiểm tra consistency: `case_status=action_required` ↔ `refund > 0`.
- Evidence verifier parse 5 format patterns bằng regex, verify existence trong CSV và ownership đúng case.

### Input, output và contract

| Thành phần              | Mô tả |
| ----------------------- | --- |
| Input                   | 4 typed handoffs: `OrderInfo`, `OrderProductInfo`, `PaymentInfo`, `DeliveryInfo`, `CustomerInfo` |
| Output                  | `PolicyDecisionResult` (T30), `VerificationReport` (T40) |
| Module phụ thuộc        | Không phụ thuộc module khác — nhận dữ liệu qua Coordinator |
| Module sử dụng output   | Coordinator (`T50`) gọi Policy Agent và Verifier Agent |
| Điều kiện lỗi cần xử lý | LLM timeout/error → canonical override; NaN trong candidate → hard gate fail |

### Cách xác minh

```bash
PYTHONPATH=src python -m pytest tests/ -v
```

- **Kết quả mong đợi:** 59 tests passed
- **Kết quả thực tế:** 59 passed in 0.03s
- **Artifact/log:** `tests/policy/test_ec_policy_v2.py`, `tests/agents/test_policy_agent.py`, `tests/validation/test_verifiers.py`

## 5. Một quyết định kỹ thuật quan trọng

- **Bối cảnh:** Cần chọn cách xử lý khi LLM output không khớp với canonical policy engine.
- **Các phương án đã cân nhắc:**
  1. **Tin LLM hoàn toàn:** Rủi ro cao — LLM ≤10B hay hallucinate số liệu và thứ tự ưu tiên.
  2. **Canonical override ngay lập tức:** Đơn giản nhưng mất audit trail từ LLM reasoning.
  3. **Canonical cross-check + retry + override:** LLM có cơ hội tự sửa, nhưng canonical luôn là ground truth.
- **Phương án đã chọn:** Phương án 3 — Canonical cross-check pattern.
- **Lý do:** LLM reasoning vẫn hữu ích cho trace/audit, nhưng tính đúng đắn (correctness) không thể phụ thuộc vào model ≤10B cho phép tính số học và thứ tự ưu tiên. Canonical engine bằng pure Python đảm bảo 100% đúng với CSV data và policy rules. Max 2 attempts để tránh loop vô hạn.
- **Bằng chứng quyết định phù hợp:** Test `test_llm_wrong_canonical_override` xác nhận canonical luôn thắng khi LLM sai; test `test_llm_error_fallback` xác nhận pipeline không crash khi LLM lỗi.

## 6. Một lỗi hoặc blocker đã xử lý

- **Triệu chứng/lỗi nguyên văn:** `remote: Permission to hungnt1402/Day09-Vinflow.git denied to xq1205. fatal: unable to access [...]: The requested URL returned error: 403`
- **Lệnh hoặc bước tái hiện:** `git push -u origin feat/t30-policy` với fine-grained PAT token.
- **Nguyên nhân gốc:** Fine-grained Personal Access Token (`github_pat_...`) chỉ có quyền trên repo của chính mình, không có quyền push lên repo của người khác (`hungnt1402/Day09-Vinflow`) dù đã được add collaborator.
- **Cách xử lý:** Tạo Classic Personal Access Token (`ghp_...`) với scope `repo`, push bằng URL format `https://username:token@github.com/owner/repo.git`.
- **Cách xác minh sau khi sửa:** Cả 2 branch `feat/t30-policy` và `feat/t40-verifier` push thành công.
- **Điều học được:** Fine-grained PAT chỉ hoạt động với repo của chính mình; cần Classic PAT với scope `repo` để push lên repo collaborator.

## 7. Hiểu biết về luồng end-to-end

1. **Dữ liệu đi từ CSV đến output JSON như thế nào?**
   InputReader đọc 50 case từ `input/input.zip`, mỗi case có `claimed_order_id`. OlistRepository load 9 CSV và index theo order_id. Coordinator dispatch 4 domain agents song song (Customer, Order/Product, Payment, Delivery) — mỗi agent query repository và trả typed handoff. Các handoff được gửi cho Policy Agent để áp EC_POLICY_V2 rules. Candidate output được assemble rồi qua Verifier Agent (deterministic hard gate). Nếu pass → ghi JSON vào staging. Sau 50 case pass → publish atomic toàn bộ `output/`.

2. **Deterministic cross-check đảm bảo chất lượng ra sao?**
   Mỗi phép tính tiền (Decimal), variance (tổng giây/3600) và policy rule đều được thực hiện bằng pure Python code, không tin phép tính của LLM. LLM chỉ cung cấp reasoning/audit trail. Canonical engine luôn là ground truth.

3. **Verifier khác policy engine ở điểm nào?**
   Policy engine quyết định *nội dung* (primary issue, refund, actions). Verifier kiểm tra *hình thức* (schema, caps, precision, NaN, evidence format) và *tính nhất quán* (status ↔ refund, evidence ↔ CSV). Policy engine chạy trước assemble; verifier chạy sau assemble như hard gate cuối cùng.

4. **Vì sao phải dùng Decimal thay vì float?**
   Binary float có lỗi precision (ví dụ `0.1 + 0.2 = 0.30000000000000004`). Với bài toán tài chính, sai số 1 cent có thể làm `reconciled` sai (threshold 0.10 BRL). Decimal với ROUND_HALF_UP đảm bảo kết quả khớp chính xác với grader.

5. **Repair được xem là thành công dựa trên artifact và metric nào?**
   Candidate qua deterministic verifier với 0 error issues. Evidence IDs tồn tại trong CSV. Financial values khớp recomputation từ canonical repository data. Trace có event `verification_passed` cho case đó.

## 8. Cam kết của thành viên

- [x] Nội dung báo cáo phản ánh đúng phần việc và mức hiểu của tôi.
- [x] Tôi có thể giải thích luồng end-to-end, không chỉ module mình phụ trách.
- [x] Tôi không ghi "đã chạy thành công" cho phần chưa được kiểm chứng.
- [x] Báo cáo không chứa `.env`, API key, token hoặc secret.
- [x] Báo cáo này không phải bản sao nguyên văn của báo cáo nhóm hoặc báo cáo thành viên khác.

**Họ và tên:** Nguyễn Xuân Quân
**Ngày xác nhận:** 2026-08-05
