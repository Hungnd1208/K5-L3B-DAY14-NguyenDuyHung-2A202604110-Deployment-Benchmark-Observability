# Deployment Information

## Public URL
https://k5-l3b-day14-nguyenduyhung-2a202604110.onrender.com

## Platform
Render (Web Service Docker + Render Key Value / Redis)

## Test Commands

### Health & Readiness Check
```bash
export BASE="https://k5-l3b-day14-nguyenduyhung-2a202604110.onrender.com"

curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/health"   # Expected: 200
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/ready"    # Expected: 200
```

### API Test (Authentication: 401 vs 200)
```bash
# Missing X-API-Key -> Expected: 401
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" \
  -H "Content-Type: application/json" \
  -d '{"question": "Hello"}'

# Valid X-API-Key -> Expected: 200
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" \
  -H "X-API-Key: YOUR_KEY" \
  -H "Content-Type: application/json" \
  -d '{"user_id": "test", "question": "Hello"}'
```

## Environment Variables Set
- `PORT` (do Render cấp tự động)
- `REDIS_URL` (trỏ tới Internal Key Value / Redis URL trên Render)
- `AGENT_API_KEY` (đặt trên Render Dashboard, không lưu trong code)
- `RATE_LIMIT_PER_MINUTE`
- `DAILY_BUDGET_USD`
- `ENVIRONMENT`

## Screenshots
- [Deployment dashboard](screenshots/dashboard.png)
- [Service running](screenshots/running.png)
- [Test results](screenshots/test.png)
