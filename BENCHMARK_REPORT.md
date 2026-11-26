# Benchmark & Observability Report — Day 14

> Copy file này thành `BENCHMARK_REPORT.md` trong repo của bạn và điền đầy đủ.
> Mọi con số phải lấy từ report JSON / CSV / screenshot thật, không ước lượng.

**Họ tên:** Nguyễn Duy Hưng — MSSV: 2A202604110
**Ngày chạy:** 2026-11-26
**Môi trường:** Windows + WSL2 (Ubuntu 24.04.4 LTS, Python 3.12.3) + Docker Desktop 29.9.3

---

## 1. SLO của agent

| SLI | SLO | Lý do chọn ngưỡng này |
|---|---|---|
| p95 latency `/ask` | `< 500 ms` | Với mock latency ~120–210ms và slow rate ~3%, 95% request thường hoàn thành dưới 250ms; ngưỡng 500ms đủ dư cho jitter & retrieval nhưng bắt được khi tail latency vượt 5% hoặc queue bị nghẽn |
| Error rate `/ask` | `< 2.0 %` | Mock upstream error rate mặc định là 1%; đặt SLO < 2% (error budget 2%) giúp chấp nhận nhiễu nhỏ thoáng qua nhưng cảnh báo khi upstream lỗi kéo dài |
| Accuracy trên golden dataset | `≥ 85 %` | Đảm bảo agent trả lời chính xác hầu hết câu hỏi cốt lõi trước khi merge/deploy và chặn regression so với baseline |

---

## 2. Benchmark hiệu năng (develop, `load_test.py`)

### 2.1 Concurrency vs latency (agent v2)

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
|---|---|---|---|---|---|---|
| 1 | 4.22 | 195.0 | 221.6 | 1708.6 | 1.33% | PASS |
| 10 | 41.73 | 190.2 | 217.8 | 1683.4 | 0.00% | PASS |
| 50 | 107.38 | 198.3 | 239.2 | 1687.0 | 1.00% | PASS |
| 100 | 74.30 | 285.9 | 2168.7 | 3174.1 | 1.33% | FAIL |

**Nhận xét:** RPS có tăng tuyến tính theo concurrency không? Vì sao?

Không. Từ `concurrency=1` (4.22 req/s) → `10` (41.73 req/s) → `50` (107.38 req/s), RPS tăng nhờ xử lý bất đồng bộ (`asyncio`). Tuy nhiên khi lên `concurrency=100`, RPS không tăng nữa mà **giảm xuống 74.30 req/s**, đồng thời `p95` nhảy vọt từ `239.2 ms` lên `2168.7 ms` (vi phạm SLO ≤ 500ms) và `p99` lên `3174.1 ms`. Nguyên nhân là khi vượt ngưỡng bão hoà của 1 process uvicorn/event loop, các request phải xếp hàng chờ xử lý (queuing delay), kéo cả throughput đi xuống và tail latency tăng mạnh.

### 2.2 Tail latency

| `MOCK_SLOW_RATE` | avg (ms) | p95 (ms) | p99 (ms) |
|---|---|---|---|
| 0 | 191.1 | 218.5 | 233.5 |
| 0.03 (mặc định) | 208.1 | 217.8 | 1651.4 |
| 0.1 | 331.3 | 1694.4 | 1712.0 |

**Nhận xét:** Chỉ số nào nhạy nhất với request chậm? Vì sao SLO không nên đặt theo average?

**`p99`** (và tiếp theo là **`p95`** khi tỉ lệ chậm vượt 5%) nhạy nhất với request chậm: khi `MOCK_SLOW_RATE` tăng từ `0` lên `0.03`, `avg` chỉ tăng nhẹ `+17.0 ms` (191.1 → 208.1 ms) và `p95` gần như không đổi, nhưng `p99` nhảy vọt hơn 7 lần lên `1651.4 ms`. Khi `MOCK_SLOW_RATE=0.1` (10% request chậm), `avg` mới là `331.3 ms` (vẫn dưới 500ms) nhưng `p95` đã vọt lên `1694.4 ms` (vi phạm SLO). Vì vậy nếu đặt SLO theo `average`, nhóm người dùng bị chậm bất thường sẽ bị che giấu hoàn toàn; SLO phải đặt theo `p95`/`p99`.

---

## 3. Benchmark chất lượng (develop, `eval/run_eval.py`)

| Chỉ số | Agent v1 | Agent v2 | Agent v2 (sau khi sửa KB) |
|---|---|---|---|
| Accuracy | 4.3% (1/23) | 91.3% (21/23) | 100.0% (23/23) |
| Avg tokens / câu | 56.9 | 109.3 | 113.7 |
| Tổng cost (USD) | $0.000401 | $0.000764 | $0.000790 |
| Cost / câu đúng (USD) | $0.00040095 | $0.00003639 | $0.00003436 |
| Quality gate | FAIL | PASS | PASS |

**Những câu v2 trả lời sai ban đầu và cách bạn sửa:**

| ID | Keyword bị thiếu | Bạn đã sửa gì |
|---|---|---|
| `security-02` | `token`, `hết hạn`, `chữ ký` | Thêm entry `["jwt"]` giải thích JWT vs API key (chữ ký số, thời điểm hết hạn, xác minh token) vào `KNOWLEDGE_BASE` trong `utils/mock_llm.py` |
| `scaling-03` | `cpu`, `memory`, `custom metrics` | Thêm entry `["hpa", "kubernetes", "autoscal"]` mô tả Kubernetes HPA scale theo CPU, memory hoặc custom metrics vào `KNOWLEDGE_BASE` trong `utils/mock_llm.py` |

**Nhận xét về trade-off chất lượng / chi phí / latency giữa v1 và v2:**

Agent v2 bổ sung bước retrieval (`RAG`) nên `avg_tokens` tăng gần gấp đôi (`56.9` → `109.3`), tổng chi phí tăng từ `$0.000401` lên `$0.000764` và `p95` tăng thêm `~22.4 ms` (`190.3` → `212.7 ms`). Đổi lại, độ chính xác tăng từ `4.3%` lên `91.3%` (và `100%` sau khi bổ sung KB), giúp **`cost / câu đúng` giảm hơn 11 lần** (`$0.00040095` xuống `$0.00003639`) — hoàn toàn xứng đáng cho production.

**Cách dùng CI Quality Gate (Exercise 7.3):** `eval/run_eval.py` trả về **exit code `1`** nếu `accuracy < --min-accuracy` hoặc có câu bị **regression** so với `--baseline` (ví dụ chạy v1 với `--baseline reports/eval_v2.json` sẽ trả exit code `1`). Trong GitHub Actions (`.github/workflows/eval.yml`), bước chạy `python eval/run_eval.py --min-accuracy 0.85 --baseline ...` sẽ tự động làm job fail và **chặn merge PR** khi agent bị suy giảm chất lượng.

---

## 4. Observability stack (production)

### 4.1 Screenshot & Quan sát Dashboard (Exercise 7.4)

- [x] Dashboard Grafana khi đang có tải (`screenshots/grafana-dashboard.png`)
- [x] Một trace trong Jaeger (`screenshots/jaeger-slow-trace.png`)
- [x] Một trace lỗi trong Jaeger có event `exception` (`screenshots/jaeger-error-trace.png`)
- [x] Trang Alerts của Prometheus với 3 alert cùng đang **firing** (`screenshots/prometheus-alert-firing.png`)

**Trả lời Exercise 7.4 (từ `screenshots/grafana-dashboard.png` và `curl -i http://localhost:8080/metrics`):**
1. **p95 và avg:** Trên Grafana khi có tải (`20.6 req/s`, `error rate 0.80%`, `in-flight = 5`), `p95` đo được `293.18 ms`, còn trên biểu đồ *Latency /ask* đường `p99` vọt lên ~`1.7–1.8s` trong khi `avg` và `p50` nằm ở mức ~`200 ms`. Khoảng cách lớn giữa `avg`/`p50` và `p99` phản ánh rõ tail latency (~3% request chậm).
2. **Chia tải của Nginx (`Requests/s theo instance`):** Nginx chia đều traffic theo round-robin cho 2 instance (`172.21.0.4:8000` và `172.21.0.8:8000`, mỗi instance ~`10 req/s` khi chạy 30 user và ~`34 req/s` khi chạy tải lớn).
3. **Vì sao `input tokens/s` lớn hơn `output tokens/s`:** Ở `agent v2`, mỗi request chèn thêm `SYSTEM_PROMPT` và tài liệu truy xuất từ `KNOWLEDGE_BASE` (RAG context) vào prompt đầu vào, nên số input tokens luôn nhiều hơn câu trả lời ngắn gọn ở output (trên Grafana ~`2.2k` vs ~`1.1k` tokens/s lúc tải 30 user).
4. **Kết quả `curl -i http://localhost:8080/metrics`:** Trả về **`404 Not Found`** từ `nginx/1.28.3` vì `nginx/nginx.conf` chủ động chặn route `location = /metrics { return 404; }`. Metric nội bộ lộ thông tin route, lưu lượng và chi phí nên chỉ cho Prometheus scrape trực tiếp trong Docker network `obs_net`, không public ra ngoài.

### 4.2 Thí nghiệm "phá hệ thống"

| # | Thay đổi | Alert nào firing | Thời gian từ lúc đổi → firing | Panel nào phản ánh rõ nhất |
|---|---|---|---|---|
| A | `MOCK_ERROR_RATE=0.2` | `AgentHighErrorRate` (`severity=critical`, value ≈ `18.0%`) | ~1m–1m30s (đạt ngưỡng `for: 1m`; ảnh chụp lúc `Active Since: 2m 37s`) | *Error rate* & *LLM calls theo kết quả* |
| B | `MOCK_SLOW_RATE=0.3` | `AgentHighLatencyP95` (`severity=warning`, value ≈ `1.90s`) | ~2m–2m30s (đạt ngưỡng `for: 2m`; ảnh chụp lúc `Active Since: 2m 43s`) | *Latency p95* & *Latency /ask — p50 / p95 / p99* |
| *(Quan sát thêm)* | Chạy tải cao liên tục qua Locust | `LLMCostBurnRateHigh` (`FIRING`) | Khi tốc độ chi tiêu vượt ngưỡng `>$2/giờ` đủ `for: 2m` | *Cost burn rate (USD/giờ)* & *LLM cost (1h)* |
| C | `LLM_MODEL=mock-llm-large` | *(Chưa chạy riêng — lý thuyết: `LLMCostBurnRateHigh` vì cost tăng ~16x)* | — | *Cost burn rate (USD/giờ)* |
| D | `docker pause` 1 instance | *(Chưa chạy riêng — lý thuyết: `AgentInstanceDown` sau `for: 30s`)* | — | *Instances up* & *Requests/s theo instance* |
| E | `AGENT_VERSION=v1` | **Không có alert nào firing** | — | *Retrieval hit ratio* (mất hit) & *Tokens/s* (giảm) |

**Thí nghiệm E không làm alert nào firing. Bạn sẽ phát hiện loại sự cố này trong production bằng cách nào?**

- Các alert hạ tầng (`AgentHighErrorRate`, `AgentHighLatencyP95`, `AgentInstanceDown`, `LLMCostBurnRateHigh`) chỉ đo sức khoẻ dịch vụ (HTTP 200/5xx, độ trễ, chi phí) nên **hệ thống vẫn xanh toàn bộ** dù chất lượng câu trả lời tụt từ 100% xuống ~4.3% khi chuyển sang `v1`.
- Để phát hiện lỗi chất lượng trong production cần: (1) chạy **eval trên golden dataset** như **quality gate** trong CI/CD trước khi deploy; (2) giám sát các chỉ số nghiệp vụ/RAG (như `agent_retrieval_total` hit ratio, `agent_info{version}` đang chạy); (3) **online eval / LLM-as-a-judge** trên mẫu traffic thật kết hợp theo dõi phản hồi người dùng (thumbs up/down).
- Tương tự ở thí nghiệm D (`docker pause`): nếu người dùng gặp lỗi `504 Gateway Timeout` ở tầng Nginx (chờ quá `proxy_read_timeout`), metric của `agent` không ghi nhận lỗi đó vì request chưa trả về từ agent — nên production cần giám sát thêm ở **tầng load balancer/Nginx** và **synthetic check từ bên ngoài**.

### 4.3 Debug bằng trace

Chọn trace từ `screenshots/jaeger-slow-trace.png` (và đối chiếu log JSON của container `agent-1`):

- `trace_id`: `9ab04823f97e76419400a9428f10d9d0`
- Tổng thời gian: `218 ms` (theo log `http_request`: `217.6 ms`)
- Span chiếm nhiều thời gian nhất: `chat mock-llm-small` (`189 ms` trên Jaeger / `188.8 ms` theo log `llm_ms`, chiếm **~86.7%** tổng thời gian request; còn `agent.retrieve_context` chỉ mất `27.0 ms`)
- Dòng log tương ứng (lấy bằng `docker compose -p k5-day14-observability logs agent | grep "9ab0482"`):

```json
{"ts": "2026-11-26T10:18:51.357362+00:00", "level": "INFO", "service": "observable-agent", "instance": "ef012b7faf5b", "event": "llm_call", "trace_id": "9ab04823f97e76419400a9428f10d9d0", "span_id": "05a17540a5b67bdf", "request_id": "0bdbfb9321be", "model": "mock-llm-small", "agent_version": "v2", "input_tokens": 69, "output_tokens": 31, "cost_usd": 2.9e-05, "llm_ms": 188.8}
{"ts": "2026-11-26T10:18:51.357672+00:00", "level": "INFO", "service": "observable-agent", "instance": "ef012b7faf5b", "event": "http_request", "trace_id": "9ab04823f97e76419400a9428f10d9d0", "span_id": "05a17540a5b67bdf", "request_id": "0bdbfb9321be", "method": "POST", "route": "/ask", "status": 200, "ms": 217.6}
```

---

## 5. Benchmark scaling (production, Locust headless, 100 users, 2 phút)

| Số instance | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
|---|---|---|---|---|---|
| 1 | 70.14 (Aggregated; `/ask`: 63.88) | 190 | 220 | 1700 | 71 / 7862 (0.90%) |
| 3 | 71.86 (Aggregated; `/ask`: 65.77) | 190 | 220 | 1700 | 66 / 7867 (0.84%) |

**Giải thích kết quả:** Scale có cải thiện p95 không? Nút thắt nằm ở đâu?

Không — `p50` (`190 ms`), `p95` (`220 ms`) và `p99` (`1700 ms`) gần như không đổi khi tăng từ 1 lên 3 instance, và tổng RPS chỉ nhích nhẹ (`70.14` → `71.86 req/s`). Có 2 nguyên nhân chính:
1. **Nút thắt nằm ở upstream LLM (`chat mock-llm-small`):** thời gian xử lý chủ yếu là chờ phản hồi từ LLM (`~150–200 ms` bình thường và `+1500 ms` cho ~3% request chậm), không phải xử lý CPU trên agent; việc tăng số replica agent không làm LLM trả lời nhanh hơn.
2. **Tải sinh ra chưa làm bão hoà 1 instance bất đồng bộ:** với 100 user trong `locustfile.py` nghỉ `wait_time = between(0.5, 2)` giây giữa các lượt (~1.45s/chu kỳ), tổng nhu cầu tối đa chỉ khoảng `~70 req/s` và FastAPI/uvicorn xử lý I/O bất đồng bộ (`async/await`) đáp ứng tốt ngay từ 1 instance. Tỉ lệ lỗi ~0.84–0.90% đều là `503` mô phỏng lỗi upstream LLM (`MOCK_ERROR_RATE=0.01`).

---

## 6. Kết luận

- 3 điều bạn học được về benchmark & observability:
  1. **Không dùng trung bình (`avg`) làm SLO:** trong thử nghiệm `MOCK_SLOW_RATE=0.03`, `avg` chỉ tăng `17 ms` nhưng `p99` nhảy lên `1651.4 ms`; và ở `0.1`, `avg` vẫn dưới ngưỡng (`331.3 ms`) trong khi `p95` vọt lên `1694.4 ms` làm fail SLO.
  2. **Hạ tầng xanh ≠ Agent trả lời đúng:** đổi sang `AGENT_VERSION=v1` không kích hoạt bất kỳ alert hạ tầng nào dù accuracy tụt từ `100%` xuống `4.3%`; bắt buộc phải có **eval trên golden dataset** và **CI quality gate** (chặn merge bằng exit code `1`) kết hợp chỉ số `cost / câu đúng`.
  3. **Liên kết Metrics ↔ Traces ↔ Structured Logs:** Prometheus/Grafana phát hiện vấn đề toàn hệ thống (4 Golden Signals), Jaeger định vị đúng span gây chậm hoặc lỗi (`chat mock-llm-small` / `LLMError`), và `trace_id` trong JSON log nối trực tiếp từ biểu đồ về đúng log chi tiết của request.
- Nếu đưa agent này lên production thật, bạn sẽ thêm metric / alert nào nữa?
  1. **Metric & Alert tầng Load Balancer / Nginx + Synthetic Probe:** theo dõi `5xx` (nhất là `502`/`504`) tại Nginx và health probe từ bên ngoài để bắt lỗi khi request timeout trước khi về tới agent.
  2. **Metric bảo mật & kiểm soát chi phí:** đếm tỉ lệ bị chặn `401` (auth fail), `429` (rate limit hit), `402` (cost guard exceeded), kết hợp alert **Redis connection/latency** vì rate limit và cost guard đều phụ thuộc Redis.
  3. **Metric chất lượng & phản hồi người dùng:** `agent_retrieval_total` (hit vs miss ratio) kèm alert khi tỉ lệ miss tăng đột biến, điểm online eval (LLM-as-a-judge) hoặc tỉ lệ feedback âm từ người dùng.
