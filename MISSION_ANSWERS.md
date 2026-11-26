# Day 14 Lab — Mission Answers

## Part 1: Localhost vs Production

### Exercise 1.1: Anti-patterns trong `01-localhost-vs-production/develop/app.py`
1. **Hardcode secrets trong mã nguồn** (dòng 17–18): `OPENAI_API_KEY = "sk-hardcoded-fake-key-never-do-this"`, `DATABASE_URL = "postgresql://admin:password123@localhost:5432/mydb"` — nếu push lên Git sẽ lộ secret ngay lập tức.
2. **Không có cấu hình qua biến môi trường** (dòng 21–22): `DEBUG = True`, `MAX_TOKENS = 500` được gán cứng trong code, không đổi được theo môi trường (dev/staging/prod) mà không sửa code.
3. **Dùng `print()` thay cho structured logging và log lộ secret** (dòng 33–34): `print(f"[DEBUG] Using key: {OPENAI_API_KEY}")` vừa khó tổng hợp/tìm kiếm log trong production, vừa làm rò rỉ API key ra log.
4. **Thiếu health check và readiness endpoint**: không có `/health` hay `/ready`, nên cloud platform hoặc load balancer không biết container còn sống hay sẵn sàng nhận traffic.
5. **Bind `localhost`, cố định `port=8000` và bật `reload=True`** (dòng 49–54): `host="localhost"` không nhận được kết nối từ ngoài container; `port=8000` cứng (không đọc `PORT` của Railway/Render); `reload=True` gây tốn tài nguyên và không ổn định ở production.
6. **Không xử lý graceful shutdown**: thiếu `lifespan` và `SIGTERM` handler nên request đang chạy có thể bị ngắt đột ngột khi container dừng.

### Exercise 1.2: Kết quả chạy bản `develop`
```text
$ curl -i -X POST "http://localhost:8000/ask?question=Hello"
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 08:07:24 GMT
server: uvicorn
content-length: 95
content-type: application/json

{"answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé."}
```

### Exercise 1.3: Bảng so sánh `develop` vs `production`
| Feature | Basic (`develop`) | Advanced (`production`) | Tại sao quan trọng? |
|---|---|---|---|
| Config & Secrets | Hardcode trực tiếp `OPENAI_API_KEY`, `DATABASE_URL`, `host="localhost"`, `port=8000` trong `app.py` | Lớp `Settings` trong `config.py` đọc từ env vars (`os.getenv`), nạp `.env` (không commit), có `validate()` fail-fast khi thiếu `AGENT_API_KEY` ở `production` | Tuân thủ 12-Factor App: tách cấu hình khỏi code để cùng một bản build chạy được trên dev/staging/prod mà không lộ secret |
| Health check | Không có `/health` và `/ready` | Có `GET /health` (liveness: trả `status`, `uptime_seconds`, `version`, `environment`) và `GET /ready` (readiness: trả `{"ready": true}` hoặc `503` khi `is_ready=False`) | Platform dựa vào `/health` để restart khi process chết; load balancer dựa vào `/ready` để biết khi nào có thể gửi traffic vào |
| Logging | Dùng `print()` plain text, thậm chí in cả `OPENAI_API_KEY` | Dùng `logging` định dạng JSON (`{"time":...,"level":...,"msg":...}`) và `json.dumps({"event": ...})` chỉ log độ dài câu hỏi/IP, không log secret | Log JSON có cấu trúc giúp công cụ thu thập log (Loki, Datadog...) parse, lọc và truy vết nhanh mà không làm rò rỉ thông tin nhạy cảm |
| Shutdown | Không có `lifespan` hay `SIGTERM`, tắt đột ngột | Có `lifespan` (`is_ready = False` khi shutdown để hoàn thành request đang xử lý) và `signal.signal(signal.SIGTERM, handle_sigterm)` | Tránh ngắt ngang request đang phục vụ người dùng khi deploy phiên bản mới hoặc scale down container |

> **Kết quả kiểm thử bản `production`:**
> ```text
> $ curl -s http://localhost:8000/health
> {"status":"ok","uptime_seconds":15.1,"version":"1.0.0","environment":"development","timestamp":"2026-11-26T08:08:28.047528+00:00"}
>
> $ curl -s http://localhost:8000/ready
> {"ready":true}
>
> $ curl -s -X POST http://localhost:8000/ask -H "Content-Type: application/json" -d '{"question": "Hello"}'
> {"question":"Hello","answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic.","model":"gpt-4o-mini"}
> ```

---

## Part 2: Docker Containerization

### Exercise 2.1: Trả lời câu hỏi Dockerfile (`02-docker/develop/Dockerfile`)
1. **Base image là gì?** `python:3.11` (bản đầy đủ gồm OS Debian + Python 3.11 + compiler/tools, dung lượng lớn ~1 GB+).
2. **Working directory là gì?** `/app` (`WORKDIR /app`), là thư mục làm việc mặc định bên trong container cho các lệnh `COPY`, `RUN`, `CMD` phía sau.
3. **Tại sao `COPY requirements.txt` trước `COPY . .`?** Để tận dụng **Docker layer cache**: file `requirements.txt` ít thay đổi hơn mã nguồn. Khi chỉ sửa code `app.py`, Docker tái sử dụng lại layer `RUN pip install ...` đã cache thay vì tải và cài lại toàn bộ thư viện.
4. **`CMD` vs `ENTRYPOINT` khác nhau thế nào?** `ENTRYPOINT` định nghĩa lệnh cố định luôn chạy khi container khởi động; `CMD` cung cấp lệnh/tham số mặc định và có thể bị ghi đè dễ dàng khi truyền tham số lúc `docker run`.

### Exercise 2.2: Build và chạy container `develop`
```text
$ curl -i -X POST "http://localhost:8000/ask?question=What%20is%20Docker%3F"
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 08:34:05 GMT
server: uvicorn
content-length: 103
content-type: application/json

{"answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!"}
```

### Exercise 2.3: So sánh dung lượng image (`docker images`)
- `my-agent:develop` (single-stage, `python:3.11`): **1.67 GB** (kích thước nội dung nén/content: `426 MB`)
- `my-agent:advanced` (multi-stage, `python:3.11-slim`): **240 MB** (kích thước nội dung nén/content: `57.4 MB`)
- Chênh lệch: **giảm ~85.6%** (`(1670 - 240) / 1670`), nhờ dùng base `python:3.11-slim` ở stage `runtime` và chỉ copy `/root/.local` + code cần thiết, bỏ lại `gcc`, `libpq-dev`, cache build ở stage `builder`.

### Exercise 2.4: Kiến trúc Docker Compose & Test qua Nginx
- Sơ đồ kiến trúc (`02-docker/production/docker-compose.yml`, network `internal`):
```text
Client ──▶ Nginx (:80) ──▶ Agent (:8000, internal) ──▶ Redis (:6379, internal)
                                                   └──▶ Qdrant (:6333, internal)
```
  *(Nginx là cổng vào duy nhất ở port 80, proxy tới `agent:8000` kèm rate limit và security headers; `agent` phụ thuộc `redis` và `qdrant` đạt trạng thái `service_healthy`.)*
- Kết quả test qua Nginx:
```text
$ curl -s http://localhost/health
{"status":"ok","uptime_seconds":36.7,"version":"2.0.0","timestamp":"2026-11-26T08:35:30.532481"}

$ curl -s -X POST http://localhost/ask -H "Content-Type: application/json" -d '{"question": "Explain microservices"}'
{"answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé."}
```

---

## Part 3: Cloud Deployment

### Deployment agent Part 6 (Exercise 3.1 hoặc 3.2)
- **Nền tảng chính:** Render (Web Service Docker + Redis / Key Value)
- **Public URL:** `https://k5-l3b-day14-nguyenduyhung-2a202604110.onrender.com`
- **Chi tiết lệnh test & biến môi trường:** xem [DEPLOYMENT.md](DEPLOYMENT.md)
- **Kết quả 4 lệnh tự kiểm CP6:**
```text
$ curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/health"
200
$ curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/ready"
200
$ curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" -H 'Content-Type: application/json' -d '{"question":"Hello"}'
401
$ curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" -H 'Content-Type: application/json' -H "X-API-Key: $AGENT_API_KEY" -d '{"question":"Hello"}'
200
```
- **Screenshots:** `screenshots/dashboard.png`, `screenshots/running.png`, `screenshots/test.png`

### So sánh `railway.toml` và `render.yaml`
| Tiêu chí | `railway.toml` | `render.yaml` |
|---|---|---|
| Định dạng & phạm vi | TOML — cấu hình **1 service** (build & deploy cho thư mục chứa file) | YAML (Blueprint / IaC) — khai báo **cả stack nhiều service** (`web`, `redis`, `envVars`...) trong một file |
| Cách chọn runtime/build | `[build] builder = "DOCKERFILE"`, `dockerfilePath = "Dockerfile"` | `runtime: docker`, `dockerfilePath: ./Dockerfile` (hoặc `runtime: python` + `buildCommand`/`startCommand`) |
| Health check & restart | `healthcheckPath = "/health"`, `healthcheckTimeout`, `restartPolicyType = "ON_FAILURE"` dưới `[deploy]` | `healthCheckPath: /health` đặt trực tiếp trong từng item của `services:` |
| Biến môi trường & secrets | Không bắt buộc khai báo trong `railway.toml`; thường set qua Dashboard hoặc `railway variables set` và tham chiếu `${{Redis.REDIS_URL}}` | Khai báo rõ trong `envVars:`; hỗ trợ `fromService` (nối tự động `REDIS_URL`), `generateValue: true` (tự sinh secret) hoặc `sync: false` (nhập tay trên dashboard, không lộ vào Git) |

- **Vì sao khác nhau:** Railway thiết kế theo hướng tối giản từng service độc lập (dùng CLI/Dashboard quản lý biến và addon), còn Render Blueprint dùng `render.yaml` như file Infrastructure-as-Code mô tả toàn bộ kiến trúc liên kết giữa Web Service, Redis và env vars để tái tạo cả hệ thống từ Git.

### Exercise 3.3: Mô tả pipeline CI/CD Cloud Run (`cloudbuild.yaml` & `service.yaml`)
- Pipeline trong `03-cloud-deployment/production-cloud-run/cloudbuild.yaml` chạy tự động qua 4 bước tuần tự (`waitFor`):
  1. **Test (`python:3.11-slim`):** cài `requirements.txt` + `pytest` và chạy toàn bộ `pytest tests/` trước khi build.
  2. **Build (`gcr.io/cloud-builders/docker`):** build Docker image gắn 2 tag (`:$COMMIT_SHA` và `:latest`), tận dụng `--cache-from` để dùng lại layer cache.
  3. **Push:** đẩy cả hai tag lên Container Registry (`gcr.io/$PROJECT_ID/ai-agent`).
  4. **Deploy (`gcloud run deploy`):** triển khai revision mới lên Cloud Run (`asia-southeast1`), giới hạn tài nguyên (`512Mi`, `1 CPU`), cấu hình `min-instances=1` (giảm cold start) đến `max-instances=10`, và lấy secret an toàn từ **Secret Manager** (`--set-secrets`) thay vì ghi trong code (tương ứng cấu hình declarative trong `service.yaml` kèm `livenessProbe` `/health` và `startupProbe` `/ready`).

---

## Part 4: API Security

### Exercise 4.1–4.3: Kết quả test `curl -i` (đã che secret/token)
- **401 (thiếu `X-API-Key` ở bản `develop`):**
```text
$ curl -i -s -X POST http://localhost:8000/ask -H "Content-Type: application/json" -d '{"question":"Hello"}'
HTTP/1.1 401 Unauthorized
date: Thu, 26 Nov 2026 08:39:44 GMT
server: uvicorn
content-length: 67
content-type: application/json

{"detail":"Missing API key. Include header: X-API-Key: <your-key>"}
```
- **200 (hợp lệ với `X-API-Key` ở bản `develop` và `Authorization: Bearer <TOKEN_REDACTED>` ở bản `production`):**
```text
# Bản develop (X-API-Key: [REDACTED])
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 08:40:17 GMT
server: uvicorn
content-length: 145
content-type: application/json

{"question":"Hello","answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic."}

# Bản production (JWT student / Bearer [REDACTED])
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 08:41:06 GMT
server: uvicorn
content-length: 215
content-type: application/json
vary: Origin
x-content-type-options: nosniff
x-frame-options: DENY
x-xss-protection: 1; mode=block
referrer-policy: strict-origin-when-cross-origin

{"question":"Explain JWT","answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic.","usage":{"requests_remaining":9,"budget_remaining_usd":2.1e-05}}
```
- **429 (vượt rate limit 10 req/phút của `student` ở vòng lặp `production`):**
```text
--- Request 1..9 ---  HTTP/1.1 200 OK   (tổng 10 request đầu thành công trong cửa sổ 60s)
--- Request 10..12 --- HTTP/1.1 429 Too Many Requests

HTTP/1.1 429 Too Many Requests
date: Thu, 26 Nov 2026 08:41:36 GMT
server: uvicorn
x-ratelimit-limit: 10
x-ratelimit-remaining: 0
x-ratelimit-reset: 1795682557
retry-after: 30
content-length: 98
content-type: application/json
vary: Origin
x-content-type-options: nosniff
x-frame-options: DENY
x-xss-protection: 1; mode=block
referrer-policy: strict-origin-when-cross-origin

{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":30}}
```

### Exercise 4.4: Cost Guard & Rate Limit
- **Thuật toán Rate Limit (`rate_limiter.py`):** dùng **Sliding Window** lưu danh sách timestamp request trong cửa sổ `window_seconds = 60` giây (`rate_limiter_user = 10 req/phút`, `rate_limiter_admin = 100 req/phút`, phân quyền theo `role` trong JWT). Để scale nhiều instance ở production, state trượt 60s cần chuyển từ `deque` trong RAM sang **Redis Sorted Set** (`ZREMRANGEBYSCORE` → `ZCARD` → `ZADD` → `EXPIRE`).
- **Cách cài đặt Cost Guard với Redis:** tính chi phí từng request theo số `input_tokens` và `output_tokens` (`cost = input/1000 * PRICE_INPUT + output/1000 * PRICE_OUTPUT`), lưu tổng chi phí theo ngày/tháng trên Redis bằng key gắn mốc thời gian (ví dụ `budget:{user_id}:{YYYY-MM}` hoặc theo ngày) kết hợp `INCRBYFLOAT` và `EXPIRE`. Trước khi gọi LLM, gọi `check_budget()` kiểm tra tổng hiện tại so với ngưỡng (`DAILY_BUDGET_USD` / `MONTHLY_BUDGET_USD`); nếu vượt ngưỡng thì chặn và trả **HTTP 402 Payment Required**.
- **Vì sao cần cả Rate Limit lẫn Cost Guard:**
  - **Rate limit** bảo vệ **tốc độ / tải** (chống spam, DDoS trong thời gian ngắn theo req/phút), nhưng không giới hạn tổng số tiền tiêu tốn qua nhiều giờ/ngày và không phân biệt prompt dài (tốn nhiều token) vs prompt ngắn.
  - **Cost guard** bảo vệ **ngân sách / tiền** (chặn kịp thời khi tổng chi phí token chạm trần ngày/tháng), nhưng không ngăn được burst traffic làm quá tải CPU/LLM trong vài giây. Kết hợp cả hai giúp vừa ổn định hệ thống vừa kiểm soát chặt chi phí LLM.

---

## Part 5: Scaling & Reliability

### Exercise 5.1–5.5: Health check, Graceful shutdown & Stateless
- **Phân biệt `/health` (liveness) vs `/ready` (readiness):**
  - `GET /health` (**Liveness probe**) kiểm tra process còn sống không (trả `200`, kèm uptime/memory). Nếu fail, platform (Railway/Render/K8s) sẽ **restart container**.
  - `GET /ready` (**Readiness probe**) kiểm tra instance đã sẵn sàng phục vụ traffic chưa (ví dụ startup xong, chưa vào trạng thái shutdown, kết nối Redis/DB ổn). Nếu trả `503`, load balancer **ngừng route traffic mới tới instance đó** nhưng không restart nó.
- **Kết quả test Graceful Shutdown (`SIGTERM`) trên `05-scaling-reliability/develop/app.py`:**
  - Gửi 2 request `POST /ask` (mỗi request xử lý ~3s) rồi gửi `kill -SIGTERM` ngay sau 0.5s: cả 2 request đều hoàn tất và trả **HTTP 200 OK** (không bị cắt ngang).
```text
$ curl -s http://localhost:8000/health
{"status":"ok","uptime_seconds":19.3,"version":"1.0.0","environment":"development","timestamp":"2026-11-26T08:45:31.436539+00:00","checks":{"memory":{"status":"ok","used_percent":12.0}}}

$ curl -s http://localhost:8000/ready
{"ready":true,"in_flight_requests":1}

# Log khi gửi SIGTERM lúc 2 request đang chạy:
INFO:     Shutting down
INFO:     127.0.0.1:52405 - "POST /ask?question=hello HTTP/1.1" 200 OK
INFO:     127.0.0.1:52406 - "POST /ask?question=docker HTTP/1.1" 200 OK
INFO:     Waiting for application shutdown.
2026-11-26 15:45:56,074 INFO 🔄 Graceful shutdown initiated...
2026-11-26 15:45:56,074 INFO ✅ Shutdown complete
INFO:     Application shutdown complete.
INFO:     Finished server process [2752]
2026-11-26 15:45:56,075 INFO Received signal 15 — uvicorn will handle graceful shutdown
```
- **Vì sao state trong RAM bị lỗi khi scale nhiều instance:** Mỗi container/worker có vùng nhớ RAM riêng. Khi Nginx chia tải (round-robin) qua 3 instance, request 1 vào Instance A lưu hội thoại ở RAM của A, request 2 sang Instance B sẽ không thấy lịch sử cũ. Ngoài ra khi container restart thì toàn bộ state trong RAM cũng mất. Đưa state (session, rate limit, cost) sang **Redis** giúp mọi instance đọc/ghi chung một nguồn dữ liệu bền vững.
- **Kết quả chạy `python test_stateless.py` với `--scale agent=3`:**
```text
Session ID: 89be345c-2f6d-41dc-995c-58e145526efb

Request 1: [instance-907abe]
  Q: What is Docker?
  A: Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!...

Request 2: [instance-b95060]
  Q: Why do we need containers?
  A: Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ O...

Request 3: [instance-3d2573]
  Q: What is Kubernetes?
  A: Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ O...

Request 4: [instance-907abe]
  Q: How does load balancing work?
  A: Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé....

Request 5: [instance-b95060]
  Q: What is Redis used for?
  A: Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận....

Total requests: 5
Instances used: {'instance-b95060', 'instance-3d2573', 'instance-907abe'}
✅ All requests served despite different instances!

--- Conversation History ---
Total messages: 10
✅ Session history preserved across all instances via Redis!
```
  - **Giải thích:** Nginx phân phối 5 request liên tiếp trong cùng `session_id` qua cả 3 container (`instance-907abe`, `instance-b95060`, `instance-3d2573`), nhưng `GET /chat/{session_id}/history` vẫn đọc đủ 10 message (5 cặp user/assistant) vì toàn bộ lịch sử được lưu tập trung trong Redis (`session:<id>`).

---

## Part 6: Final Project (`06-lab-complete/`)

### Output `python check_production_ready.py` (`PASS 12/12`)
```text
================================================================
  📋 Checklist Deliverable
     ✅ Dockerfile (multi-stage, < 500 MB)
     ✅ docker-compose.yml (agent + redis)
     ✅ .dockerignore
     ✅ Health check endpoint (GET /health)
     ✅ Readiness endpoint (GET /ready)
     ✅ API Key authentication
     ✅ Rate limiting
     ✅ Cost guard
     ✅ Config từ environment variables
     ✅ Structured logging
     ✅ Graceful shutdown
     ✅ Public URL ready (Railway / Render config)
----------------------------------------------------------------
  Result: 12/12 tiêu chí đạt · 43/43 checks passed
  🎉 PASS 12/12 — PRODUCTION READY! Deploy nào!
================================================================
```

---

## AI log

| Thời điểm / Mục | Đã hỏi AI gì | Nhận được gì | Tự sửa & tự kiểm tra thế nào |
|---|---|---|---|
| Part 1 (Exercise 1.1–1.3) | Hỗ trợ tổng hợp anti-patterns trong `develop/app.py` và bảng so sánh `develop` vs `production` | Danh sách 6 anti-patterns kèm số dòng và bảng đối chiếu 12-Factor | Đã tự chạy cả bản `develop` và `production` trong WSL2, đối chiếu trực tiếp source code và xác minh bằng `curl` |
| Part 2 (Exercise 2.1–2.4) | Hỗ trợ giải thích layer cache, multi-stage build và tóm tắt sơ đồ Docker Compose | Câu trả lời lý thuyết Dockerfile và giải thích giảm dung lượng | Đã tự build 2 image (`1.67GB` vs `240MB`), chạy container `develop` và stack Compose qua Nginx trong WSL2 để lấy số liệu thật |
| Part 4 (Exercise 4.1–4.4) | Hỗ trợ tổng hợp cơ chế Sliding Window, Redis Cost Guard và phân biệt vai trò Rate Limit vs Cost Guard | Giải thích thuật toán và kiến trúc bảo vệ API | Đã tự chạy test `401`, `200`, `429` trên `04-api-gateway/develop` và `production` trong WSL2 bằng `curl -i` |
| Part 5 (Exercise 5.1–5.5) | Hỗ trợ đối chiếu liveness vs readiness và giải thích cơ chế stateless với Redis | Tóm tắt phân biệt probe và lý do stateless | Đã tự chạy test `SIGTERM` trên `05-scaling-reliability/develop` và `test_stateless.py` với `--scale agent=3` trong WSL2 |
| Part 6 (`06-lab-complete/`) | Hỗ trợ thiết kế & hoàn thiện các module `config.py`, `redis_client.py`, `auth.py`, `rate_limiter.py`, `cost_guard.py`, `main.py`, `Dockerfile`, `docker-compose.yml`, `railway.toml`, `render.yaml` | Mã nguồn theo chuẩn hợp đồng 12 tiêu chí (Redis sliding window, JSON log, non-root multi-stage Docker, SIGTERM chaining) | Đã chạy đầy đủ `python check_production_ready.py` trong WSL2 với Docker thật, đạt `PASS 12/12` (`43/43 checks passed`, image `238 MB`, `docker stop` `1.2s`) |
| Part 3 (CP6 & Exercise 3.3) | Hỗ trợ so sánh `railway.toml` vs `render.yaml`, tóm tắt pipeline `cloudbuild.yaml`/`service.yaml` và viết `DEPLOYMENT.md` | Bảng đối chiếu 2 nền tảng và tóm tắt 4 bước CI/CD Cloud Run | Đã deploy agent Part 6 + Redis lên Render, xác minh trực tiếp 4 lệnh `curl` (`200`, `200`, `401`, `200`) với URL public thật |
| Part 7 (CP7 & CP8) | Hỗ trợ bổ sung 2 entry `KNOWLEDGE_BASE` (`jwt`, `hpa`) trong `mock_llm.py`, sửa thiếu `PYTHONUSERBASE` trong `production/Dockerfile` và tổng hợp phân tích cho `BENCHMARK_REPORT.md` | 2 entry KB mới, fix Dockerfile non-root và khung phân tích SLO/tail latency/tracing | Đã tự chạy toàn bộ `load_test.py`, `run_eval.py` (`eval_v2_fixed.json` đạt `23/23`), Locust (`scale_1`/`scale_3`), đối chiếu ảnh Grafana/Jaeger/Prometheus và grep `trace_id` log JSON thật |
