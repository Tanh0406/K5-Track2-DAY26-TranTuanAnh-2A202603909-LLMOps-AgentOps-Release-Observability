# Báo cáo cá nhân · Day26 Release gate — TranTuanAnh-2A202603909

> Mọi số liệu bên dưới lấy từ report JSON trong `submission/reports/`, `release/registry.json`, `release/audit_log.jsonl` và trace trên Langfuse Cloud của chính tôi. Giờ trong báo cáo là UTC (GMT+7 = UTC + 7).

## 1. Thông tin

- Họ tên: Trần Tuấn Anh
- MSSV (trùng `student.yaml`): 2A202603909
- Email: 26ai.anhtt6@vinuni.edu.vn
- Link repository: https://github.com/Tanh0406/K5-Track2-DAY26-TranTuanAnh-2A202603909-LLMOps-AgentOps-Release-Observability
- Dataset version (in ra khi chạy `eval`): `ds-f15046eda5` (bộ chính, 20 ticket) · `ds-8fef0c3c26` (bộ peak, 20 ticket)
- Hệ điều hành / Python: Windows 10 Pro 19045 / Python 3.11.9 (venv), google-adk 2.16.1, langfuse 4.18.0

## 2. CP1 — Trace agent ADK

Lần chạy thành công: 2026-12-12 10:17:51–10:17:59 UTC, model `gemini-3.5-flash-lite` (log: [cp1-run.log](../../submission/evidence/cp1-run.log), danh sách trace: [cp1-traces.txt](../../submission/evidence/cp1-traces.txt)).

| Example | Trace id | Điều thấy được trong trace |
|---|---|---|
| 1 — tool call | `6baef4ca272fa8a077e807c0f43405dd` | `invocation [hello_app]` → `agent_run [hello_agent]` → `call_llm` → **TOOL `say_hello`** → `call_llm` (output "Hello Langfuse 👋") |
| 2 — named trace | `06fce51d2ac460b0a4a97fb2ba3bafea` | `langfuse.trace.name = hello-agent-request`, `tags = [google-adk, cookbook]`, metadata `example = named-trace` |
| 3 — pipeline | `08267339da10bffc520ecb08c3af5cdd` | `invoke_workflow research_pipeline` → `agent_run [researcher]` (20 in / 49 out token) → `agent_run [writer]` (107 in / 40 out token); writer tóm tắt đúng 2 ý researcher tìm được qua `{research_facts}` |
| 4 — score | `7e7dc9503f0ceb8053cd28cf840e0044` | span `adk-request` bọc agent; score `user-feedback` = 1, NUMERIC, comment "The answer was helpful." (script in `Scored trace_id: 7e7dc950…`) |

Ảnh: `submission/evidence/cp1-trace-example1.png`, `cp1-trace-named.png`, `cp1-trace-pipeline.png`, `cp1-trace-score.png`.

**Vì sao Example 2 phải dùng `run_async()`:** `propagate_attributes(...)` gắn tên/tag/metadata vào **OpenTelemetry context hiện tại** (contextvars), và chỉ span được tạo *trong* context đó mới nhận các attribute này. `runner.run()` là wrapper đồng bộ: trong google-adk 2.16 nó tạo thread `_asyncio_thread_main` gọi `asyncio.run(...)` (`google/adk/runners.py`), mà thread mới không kế thừa contextvars, nên context của `with propagate_attributes` không đi theo, và span ADK sinh ra không có tên/tag. `run_async()` chạy ngay trong coroutine hiện tại nên context được giữ nguyên. Bằng chứng trong trace của tôi: span con `say_hello` của trace Example 2 (`06fce51d…`) mang `attributes.langfuse.trace.name = hello-agent-request` và `example = named-trace`. Trace Example 1 (`6baef4ca…`, chạy bằng `run()`) không có tên hay tag nào, chỉ có tên mặc định `invocation [hello_app]`.

## 3. CP2 — Release unit và baseline

- **Digest của v1:** `sha256:417e8368e80dc27a` (registry: v1, `langfuse_version = 1`, nhãn `production` lúc `init`).
- **Trường trong digest:** `model`, `params`, `prompt`, `tools` (`PINNED_FIELDS`). Đây là những thứ quyết định hành vi: đổi temperature, max_tokens, một chữ trong prompt hay tên tham số tool đều làm output khác, nên phải ra digest khác. **Không nằm trong digest:** `name`, `description`, `commit_message`. Đây là mô tả cho người đọc; sửa lỗi chính tả trong mô tả không được tạo ra một "phiên bản hành vi" mới. Digest chuẩn hóa bằng `json.dumps(sort_keys=True, separators=(",", ":"), ensure_ascii=False)` nên không phụ thuộc thứ tự key, kể cả key lồng trong `params` (test `test_digest_independent_of_nested_key_order`).
- **Metric baseline v1** (`submission/reports/eval-v1-417e8368.json`, traced):

  | score | category | priority | escalate | json_valid | tool_error | p95 | cost/item |
  |---|---|---|---|---|---|---|---|
  | 76.7% | 90.0% | **60.0%** | 80.0% | 95.0% | 0.0% | 1056 ms | $0.000064 |

- **Field yếu nhất: `priority` (60%, 8/20 ticket sai).** Prompt v1 chỉ ghi "priority là P1, P2 hoặc P3", không có luật nào để phân biệt. Hai trace minh họa (lọc Langfuse theo version `v1-417e8368`):
  - `08c1fc2b3a3b8d11ea6b1675db21fbf8`, ticket **T027** "Làm sao để đổi số điện thoại trên tài khoản LogiX của tôi?": gold `khac/P3`, v1 trả `"priority": "P1"`. Một câu hỏi tài khoản bị đẩy lên mức khẩn cấp nhất.
  - `a55564649974c09f6d9cdf8a23d9afb1`, ticket **T053** "…tủ lạnh mini đã quá hạn **8 ngày**…": gold `P1`, v1 trả `"priority": "P2"`. Ngược lại, ca trễ nặng lại bị hạ mức.
  - Thêm: `6fb479f36ae66447c4c2d7528780f993` (T016, sai số nhà: gold P2/escalate=false, v1 trả P3/escalate=true).
- **Sửa `v1.yaml` sau khi đăng ký** ([cp2-edit-v1-immutable.log](../../submission/evidence/cp2-edit-v1-immutable.log)): tôi đổi temperature 0.2 → 0.3 rồi chạy `eval --label production`. CLI dừng với lỗi *"File release/bundles/v1.yaml đã bị sửa sau khi đăng ký: digest sha256:f749318531a3be89 khác sha256:417e8368e80dc27a trong registry"* (exit 1). Sau đó tôi đã hoàn tác (`git status` sạch). Như vậy là đúng: version là **bất biến**, "v1" phải luôn nghĩa là đúng thứ đã đo và đã chạy, nếu không thì rollback về v1 sẽ khôi phục một thứ khác với thứ từng chạy production. Muốn thay đổi thì tạo bundle mới (version mới). Chỉ **nhãn** `production` là di động.

## 4. CP3 — Eval gate

- **Lần INCONCLUSIVE** ([cp3-gate-inconclusive.txt](../../submission/evidence/cp3-gate-inconclusive.txt)):
  `eval --bundle release/bundles/v1.yaml --limit 10 --out submission/reports/eval-v1-limit10.json`, rồi
  `gate --baseline submission/reports/eval-v1-417e8368.json --candidate submission/reports/eval-v1-limit10.json` → **INCONCLUSIVE** (exit 2), lý do `candidate: n=10 < min_samples=15`. Điều đáng chú ý: mẫu 10 ticket cho **score 80.0%**, *cao hơn* baseline đầy đủ 76.7%, dù là **cùng một bundle**. Mẫu nhỏ có thể trông tốt hơn mà không có gì cải thiện thật.
- **Lần thử với `scratch/v1-temp.yaml`** (bản sao v1, chỉ đổi temperature 0.2 → 0.4, digest `sha256:f7dfcfa415aa7535`; [cp3-gate-scratch.txt](../../submission/evidence/cp3-gate-scratch.txt)) → **FAIL** (exit 1):

  | check | giá trị | ngưỡng | kết quả |
  |---|---|---|---|
  | json_valid_rate | 0.95 | ≥ 0.95 | OK |
  | tool_error_rate | 0.00 | ≤ 0.05 | OK |
  | **score_drop** | **0.05** (76.7% → 71.7%) | ≤ 0.02 | **X** |
  | p95_latency_ratio | 1.00 | ≤ 1.3 | OK |
  | cost_ratio | 1.00 | ≤ 2.0 | OK |

  Temperature 0.4 vượt 0.3 nên mock LLM bị phạt (0.4 − 0.3) × 0.2 = 0.02 vào xác suất đúng của mọi field: category 90 → 85%, escalate 80 → 70%. JSON, tool, latency và cost không đổi, nên chỉ check so với baseline bắt được.
- **INCONCLUSIVE khác FAIL:** FAIL nghĩa là *đã đủ bằng chứng* và bằng chứng cho thấy bản này tệ hơn. INCONCLUSIVE nghĩa là *chưa đủ bằng chứng để kết luận* (n nhỏ, judge chưa chấm đủ, thiếu metric). Coi INCONCLUSIVE là PASS tức là cho phát hành thứ chưa được đo: ví dụ ở trên, 10 ticket cho 80% "đẹp" hơn thật. Ở CP4, lần `--judge-timeout 0.3` chỉ chấm được 13/20 ticket và v2 hiện **100%**, nhưng gate vẫn PAUSED. Hành động đúng với INCONCLUSIVE là *đợi / chạy thêm*, không phải *chặn* (FAIL) và cũng không phải *cho qua*. Vì vậy release ghi `paused`, không phải `blocked`.
- **Vì sao `score_drop` so với baseline:** ngưỡng tuyệt đối không biết production hiện đang ở mức nào. Bản scratch có 71.7%; nếu policy chỉ đòi "score ≥ 70%" thì nó PASS, dù thực tế làm hỏng 5 điểm so với thứ đang chạy. So với baseline (cùng bộ ticket, cùng seed) thì phát hiện đúng regression 5 điểm, và ngưỡng tự "nâng" theo mỗi lần production tốt lên (sau CP4, baseline là 93.3%).

## 5. CP4 — Candidate và phát hành

- **Sửa gì trong `v2.yaml`**, nhắm vào `priority` (60%) đã tìm ở CP2. Model giữ nguyên `logix-mini`, temperature 0.2, max_tokens 256, tool giữ nguyên. Chỉ sửa prompt:
  1. Luật priority rõ ràng cho từng mức: `P1: giao trễ từ 6 ngày, hoặc trễ từ 5 ngày với khách VIP; hàng hỏng giá trị cao hoặc khách VIP; khách dọa báo chí/luật sư.` / `P2: …` / `P3: câu hỏi chung không gắn đơn, hoặc giao trễ không quá 1 ngày.` Luật này rút ra từ việc đọc ticket: T053 (trễ 8 ngày) phải là P1, T027 (câu hỏi tài khoản) phải là P3.
  2. Luật escalate: `Chỉ escalate = true khi priority là P1`. Field yếu thứ hai (80%) là do v1 escalate bừa, ví dụ T016, T054.
  3. Một ví dụ few-shot ra đúng định dạng JSON.
- **Metric v1 → v2** (cùng release `rel-63caf2ad9d`, cùng 20 ticket, `ds-f15046eda5`):

| Metric | v1 | v2 |
|---|---|---|
| score | 76.7% | **93.3%** (+16.7 điểm) |
| category / priority / escalate | 90.0% / 60.0% / 80.0% | 90.0% / **95.0%** / **95.0%** |
| json_valid / tool_error | 95.0% / 0.0% | 95.0% / 0.0% |
| p95 latency | 1056.1 ms | 1112.9 ms (×1.054) |
| cost / item | $0.000064 | $0.000085 (×1.328) |

- **Đánh đổi:** prompt dài hơn (393 → 820 ký tự, +427) làm tăng prompt token. Cost tăng **32.8%** (giới hạn ×2.0, còn dư khá xa). p95 tăng **5.4%** (giới hạn ×1.3). Category không đổi (90%) vì prompt v1 đã liệt kê đủ category; muốn tăng tiếp thì cần định nghĩa từng category. Đổi sang `logix-pro` không đáng: chỉ thêm khoảng 3 điểm mà latency và cost tăng rất mạnh (và đề cấm).
- **Release:**
  - `release --candidate release/bundles/v2.yaml --judge-timeout 0.3` → **PAUSED**, release `rel-d33b623805`, lý do `judge_coverage=0.65 < 0.9` cho cả baseline và candidate. Evidence: `submission/reports/rel-d33b623805-{baseline,candidate,gate}.json`, log [cp4-release-paused.txt](../../submission/evidence/cp4-release-paused.txt). Production vẫn v1.
  - `release --candidate release/bundles/v2.yaml` → **PROMOTED**, release `rel-63caf2ad9d`, gate PASS 5/5 check. Evidence: `submission/reports/rel-63caf2ad9d-{baseline,candidate,gate}.json`, log [cp4-release-promoted.txt](../../submission/evidence/cp4-release-promoted.txt). Production → v2 `sha256:2fb7f8af5acf02cf`.
- **PR có check `eval-gate` xanh:** https://github.com/Tanh0406/K5-Track2-DAY26-TranTuanAnh-2A202603909-LLMOps-AgentOps-Release-Observability/pull/1 (ảnh `submission/evidence/cp4-pr-green.png`, `cp4-pr-green-checks.png`; check `eval-gate` on `pull_request`: GATE PASS). Chạy `ci` ở local trước: [cp4-ci-v2-local.txt](../../submission/evidence/cp4-ci-v2-local.txt) (PASS, exit 0).
- **So sánh trace v1 và v2 trên cùng ticket** (release `rel-63caf2ad9d`, version `v1-417e8368` và `cand-2fb7f8af`; ảnh `cp4-trace-v1-vs-v2.png`, từng trace: `cp4-trace-T053-v1.png`, `cp4-trace-T053-v2.png`, `cp4-trace-T027-v1.png`, `cp4-trace-T027-v2.png`):
  - T053 (trễ 8 ngày): v1 `5d59e9547c165d4e4ef7903a4395c82a` → `"priority": "P2"` (sai) · v2 `8a7d96812ff648764c211f19191bfd16` → `"priority": "P1"` (đúng).
  - T027 (câu hỏi tài khoản): v1 `ff33b7d563b7e2a25e263f6237052a47` → `P1` (sai) · v2 `9d84477938f04b518953a01202ac1711` → `P3` (đúng).

## 6. CP5 — Báo cáo sự cố hotfix

**Timeline** (2026-12-12, UTC; audit `release/audit_log.jsonl`):

| Giờ (UTC) | Sự kiện | Release id |
|---|---|---|
| 10:30:34 | v2 đang ở production (PROMOTED) | `rel-63caf2ad9d` |
| ~10:30:50 | Đồng nghiệp đẩy hotfix: `make-fault` sinh `release/bundles/v3-hotfix.yaml`, commit message *"Giảm chi phí output token theo yêu cầu tài chính"*, digest `sha256:1167deaa6f321120` | — |
| — | PR thêm `v3-hotfix.yaml` → check `eval-gate` **đỏ**, không merge | PR #2 |
| 10:30:58 | `release --candidate v3-hotfix.yaml` → gate FAIL → **BLOCKED**, production giữ v2 | `rel-5b35711d75` |
| 10:31:04 | Sales ép lên → override `emergency-promotion-v1`, ticket `INC-2612` → **OVERRIDE-PROMOTED**, production = v3 | `rel-8852db56f8` |
| ~10:31:10 | `eval --label production` để quan sát: score **0.0%**, json_valid **0.0%** → phát hiện regression trên Langfuse | `eval-production-after-override.json` |
| 10:31:19 | `rollback --to-version 2 --ticket INC-2612` → **ROLLED-BACK**, production = v2 | `rel-116847c221` |

**Thay đổi trong hotfix** ([cp5-diff-v2-v3.txt](../../submission/evidence/cp5-diff-v2-v3.txt)):
```
Trường pinned khác nhau: ['params']
  params:
    - {"temperature": 0.2, "max_tokens": 256}
    + {"temperature": 0.2, "max_tokens": 40}
```
Prompt, model và tool giữ nguyên; chỉ `max_tokens` bị giảm 256 → 40.

**Nguyên nhân gốc và chuỗi bằng chứng:**
1. *Trường bị đổi:* `params.max_tokens` 256 → 40 (diff ở trên). Mục đích ghi trong commit message là "giảm chi phí output token".
2. *Biểu hiện trong trace* (lọc Langfuse theo version `cand-1167deaa` / `v3-1167deaa`): mọi generation có `finish_reason = length` (Langfuse đánh dấu WARNING "JSON không hợp lệ (finish_reason=length)", score `json_valid = 0`), output bị cắt cụt giữa chuỗi summary nên không parse được JSON:
   - `c2365622e66be4c48f71a373d9f045cc` (T013, release blocked): output kết thúc `…"summary": "[hang_hong/P1] Đơn LX636102: màn hình 27 inch ` (không có `"}`).
   - `a08e979e595976e0a8e160898a23b51c` (T016, release blocked): output kết thúc `…[sai_dia_chi/P2] Đơn LX304038 ghi sai số nh`.
   - Sau override, trên production: `e8df01f7fb3903e2beda5b3946956176` (T013) và `8c833c9c9b78795c63a40ef3ef5aec30` (T016), cùng biểu hiện.
   Output đầy đủ của v2 cần 54–63 token (`len(json)/3 + 8`), còn max_tokens = 40 thì cắt ở khoảng 120 ký tự, nên **20/20** ticket bị cắt.
3. *Check gate hỏng* (`rel-5b35711d75-gate.json`):
   | check | v3-hotfix | ngưỡng | |
   |---|---|---|---|
   | json_valid_rate | **0.00** | ≥ 0.95 | X |
   | score_drop | **0.9333** (93.3% → 0%) | ≤ 0.02 | X |
   | tool_error_rate | 0.00 | ≤ 0.05 | OK |
   | p95_latency_ratio | 0.887 | ≤ 1.3 | OK |
   | cost_ratio | **0.859** | ≤ 2.0 | OK |

   Commit message *không sai*: cost giảm thật 14% ($0.000085 → $0.000073) và latency còn giảm 11%. Nhưng vì JSON hỏng nên mọi field đều bị chấm sai. Đây đúng là kiểu "hotfix nghe rất hợp lý" mà người review chỉ đọc message sẽ cho qua.

**Nếu policy chỉ có ngưỡng tuyệt đối:** với lỗi của tôi thì **vẫn bị bắt**, vì `json_valid_rate = 0.00 < 0.95` là check tuyệt đối. Lỗi max_tokens phá hỏng *định dạng*, thứ mà ngưỡng tuyệt đối có đo. Nhưng nếu đồng nghiệp chỉ giảm max_tokens xuống mức vừa đủ để JSON hợp lệ mà nội dung kém hơn, hoặc đổi temperature như bản scratch ở CP3 (json_valid 0.95, tool_error 0, score 71.7%, tụt 5 điểm), thì policy chỉ có ngưỡng tuyệt đối **sẽ không bắt được**, chỉ `score_drop` so với baseline mới bắt được.

**Override:** reason *"Sales yêu cầu lên hotfix giảm chi phí token ngay trong tối nay dù gate FAIL"*, ticket `INC-2612`, tên override `emergency-promotion-v1` (nằm trong `allowed_overrides`). Audit ghi lại đủ `decision = FAIL`, `action = override-promoted`, dict override, actor, digest và evidence. Override nên được kiểm soát thế nào:
- Chỉ các tên override có trong policy (đã làm). Thiếu reason hoặc ticket thì `ValueError`, không ghi audit, không promote (đã làm, có test).
- Cần **người thứ hai phê duyệt** (không phải chính người đẩy hotfix), kèm on-call được báo.
- Override phải đi kèm **canary / thời hạn**: tự rollback nếu metric production tụt sau N phút. Phải có **post-mortem bắt buộc**. Nên cấm override khi check *an toàn tuyệt đối* (json_valid, tool_error) hỏng nặng: ở đây json_valid = 0, không có lý do kinh doanh nào biện minh được.

**Rollback** ([cp5-rollback.txt](../../submission/evidence/cp5-rollback.txt)): lệnh `python src/run.py rollback --to-version 2 --reason "Hotfix v3 (max_tokens 40) làm JSON hỏng 100%, score 0% trên production" --ticket INC-2612`. Theo audit, từ lúc override (10:31:04) đến lúc rollback xong (10:31:19) là **15 giây**, gồm cả lần eval quan sát production; riêng lệnh rollback chỉ là một lần ghi registry và dời nhãn Langfuse, xong gần như tức thì. Cần: số version đích (v2, biết từ `status`/audit), lý do và ticket. Nhanh hơn rollback code vì **không build, không deploy lại, không chạy eval**: v2 là version bất biến đã đăng ký, có digest, đã qua gate. Ta chỉ dời **nhãn** `production` từ v3 về v2 (`label_history` trong registry ghi `from 3 → to 2`). Rollback code phải revert commit, chạy CI, build và deploy lại, mất hàng phút đến hàng giờ, và có thể kéo theo thay đổi khác.

**Phòng ngừa:**
- `eval-gate` là **required status check** trên branch protection của `main`: PR đỏ không merge được.
- Thêm check tuyệt đối `truncation_rate` (finish_reason = length) ≤ 1%, và một luật lint bundle: `max_tokens` không được nhỏ hơn độ dài output p99 đã quan sát.
- Override bắt buộc 2 người duyệt, tự rollback khi metric production tụt, và không cho override khi `json_valid_rate` < 50%.
- Phát hành qua canary (B1): hotfix chỉ nhận 5% session mới trước; analyzer FAIL thì abort.

**PR có check `eval-gate` đỏ:** https://github.com/Tanh0406/K5-Track2-DAY26-TranTuanAnh-2A202603909-LLMOps-AgentOps-Release-Observability/pull/2 (ảnh `submission/evidence/cp5-pr-red.png`, `cp5-pr-red-checks.png`; GATE FAIL, không merge). Gate local: [cp5-ci-v3-local.txt](../../submission/evidence/cp5-ci-v3-local.txt) (FAIL, exit 1).

**Trạng thái cuối** ([cp5-status-final.txt](../../submission/evidence/cp5-status-final.txt)): `production -> v2 sha256:2fb7f8af5acf02cf`. 5 dòng audit cuối: `paused`, `promoted`, `blocked`, `override-promoted`, `rolled-back`.

## 7. Bonus

- **B1 — Canary** (`src/lab/canary.py`, `tests/test_my_canary.py`, 4 test):
  - `test_open_sessions_keep_cohort_when_ramping_up`: gán 400 session ở 5%, rồi tăng lên 25% và 50%; mọi session đang mở phải giữ cohort cũ. Test này có kiểm tra trước rằng tồn tại session có bucket < 50 nhưng đang ở stable, nên **fail nếu `assign` bốc thăm lại** theo tỉ lệ hiện tại.
  - `test_new_sessions_follow_current_percent`: session mới thì `bucket < percent` → canary.
  - `test_abort_drains_canary_and_routes_new_sessions_to_stable`: `abort()` trả danh sách session canary đã sắp xếp; session cũ vẫn giữ cohort để drain có kiểm soát; mọi session mới đều đi stable, kể cả khi `set_percent(100)` sau abort.
  - `test_end_session_releases_assignment`: ticket đóng rồi mở lại thì được gán lại theo tỉ lệ mới.
  - **Vì sao hash ổn định theo session_id vẫn chưa đủ:** hash cho ra một bucket cố định (ví dụ 17), nhưng nếu mỗi lượt lại so `bucket < canary_percent` *hiện tại* thì session bucket 17 là stable khi ở 5% và **thành canary khi tăng lên 25%**. Ticket đang mở bị đổi bundle giữa hội thoại, cùng một khách nhận hai cách phân loại khác nhau, và metric canary bị lẫn. Router phải **lưu lại** cohort ở lượt đầu (`assignments`) và chỉ áp tỉ lệ mới cho session *mới*.
- **B2 — Drift** ([b2-drift.txt](../../submission/evidence/b2-drift.txt), [b2-eval-peak.txt](../../submission/evidence/b2-eval-peak.txt)):
  - `python src/run.py drift`: **PSI = 0.6500 → drift**. Ở mùa cao điểm, `giao_tre` tăng 25% → 57.5%, `hang_hong` giảm 20% → 5%, `khac` giảm 20% → 10%.
  - Production (v2, bundle **không đổi**, digest `sha256:2fb7f8af5acf02cf`) trên peak (`ds-8fef0c3c26`): **score 90.0%** (cat 85.0%, pri 95.0%, esc 90.0%), so với 93.3% (cat 90.0%, pri 95.0%, esc 95.0%) trên bộ thường; p95 1138 ms so với 1113 ms. Vậy là **metric production đổi dù bundle không đổi**: đầu vào khác thì tập ticket khó và dễ khác, và metric giảm 3.3 điểm. Khi thấy score tụt, phải kiểm tra drift đầu vào trước khi đổ lỗi cho release.
  - **Ngưỡng cảnh báo đề xuất (tránh báo động giả):** tôi tính thêm PSI giữa 20 ticket của tôi và toàn bộ 60 ticket thường (*cùng* phân phối gốc) thì ra **0.228**, tức đã vượt 0.2 chỉ vì cỡ mẫu nhỏ. Vì vậy:
    1. Chỉ tính PSI khi cửa sổ có ≥ 200 ticket (hoặc dùng cửa sổ trượt 24h), và so với baseline lớn (toàn bộ dữ liệu tháng trước), không so với một mẫu 20.
    2. `watch` khi PSI 0.1–0.2, **cảnh báo** khi PSI > 0.25 *liên tiếp 2 cửa sổ*.
    3. Chỉ page on-call khi drift đi kèm metric chất lượng tụt (ví dụ score trên mẫu được chấm tụt > 3 điểm) hoặc tỉ lệ `giao_tre` tăng gấp đôi. Drift đơn thuần thì chỉ tạo ticket để xem lại prompt và bộ eval cho mùa cao điểm.

## 8. Khó khăn và cách xử lý

- **Gemini 503 ở CP1** (2026-12-12 khoảng 10:12–10:17 UTC): với `gemini-3.5-flash`, script treo ở Example 1 rồi văng `google.genai.errors.ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand…'}}` sau nhiều lần retry của tenacity. Cách xử lý: chạy với `GEMINI_MODEL=gemini-3.5-flash-lite` (gợi ý trong `.env.example`) thì chạy hết 4 example trong 8 giây. Các trace dở dang của lần thử trước vẫn nằm trên Langfuse (ví dụ `192caecbccb7671533a677fed34d7a21`, `75ccd5774738852e7c15aa16df54f324`); trace dùng làm bằng chứng là của lần chạy lúc 10:17:51.
- **API đọc trace của Langfuse:** `GET /api/public/traces` trả 410 `LANGFUSE_V3_API_REMOVED` (Langfuse Cloud gỡ endpoint này từ 2026-11-16). Tôi chuyển sang `GET /api/public/v2/observations` (nhóm theo `traceId`) và `GET /api/public/v3/scores` để lấy trace id và xác nhận tag, metadata, score.
- **GitHub Actions không chạy trên event `pull_request`:** repo là fork của repo đề bài; workflow `eval-gate` chạy được bằng `workflow_dispatch` (run 48963204896 và 48963444877 trên nhánh `cp4-v2`, đều success) nhưng PR không nhận check. Phải bật workflow cho fork trong tab Actions.
- **Tên report bị trùng:** `eval --bundle v1.yaml --limit 10` mặc định ghi vào `eval-v1-417e8368.json`, sẽ đè lên report baseline. Tôi dùng `--out submission/reports/eval-v1-limit10.json`.

## 9. Tự đánh giá

- Điểm tự chấm: C1 9/10 (đủ 4 trace + giải thích `run_async`; ảnh chụp tự bổ sung) · C2 14/15 · C3 24/25 · C4 18/20 (trừ nếu ảnh PR xanh thiếu) · C5 19/20 · C6 8/10 · Bonus B1 5/5, B2 5/5.
- Điều học được nhiều nhất: gate phải trả lời "đã đủ bằng chứng chưa" chứ không phải "điểm có đẹp không". Lần PAUSED, v2 trông như 100% trên 13 ticket; mẫu 10 ticket cho v1 80% > 76.7%; còn hotfix thì giảm cost 14% thật nhưng phá 100% JSON. Cả ba trường hợp đều trông tốt nếu chỉ nhìn một con số. Cặp **version bất biến + nhãn di động** biến rollback thành một thao tác dời nhãn mất vài giây.

## 10. Tài liệu tham khảo

- Tài liệu đã dùng: slide Day26 (§1–§5); README/CHECKPOINTS/RUBRIC của repo; Langfuse Cookbook "Observability for Google ADK"; Langfuse docs về migration API (`/api/public/v2/observations`, `/api/public/v3/scores`); mã nguồn google-adk 2.16 (`google/adk/workflow/_graph.py`, cú pháp edge `("START", researcher, writer)`).
- Công cụ AI đã dùng: **Claude Code (Claude Opus)**, dùng để đọc repo, cài các TODO (digest, gate, release, canary, psi, CP1), viết test riêng, chạy các lệnh CLI, trích trace id và metric từ report, và soạn nháp báo cáo này. Tôi đã đọc lại, kiểm tra số liệu với report JSON và chịu trách nhiệm với nội dung.
