# Twiggy Genie

Twiggy Genie is a full-stack, AI-powered food ordering platform built with **React 19 + Vite**, **FastAPI**, **PostgreSQL**, **Streamable HTTP MCP**, **Leaflet + OpenStreetMap**, and **Groq** (exclusive LLM provider for Genie).

Users can discover safe restaurants, manage carts, choose independent delivery locations on an interactive map, place confirmation-gated orders, and track deliveries live through:
1. The **Twiggy Genie** web assistant (SSE streaming, live tool traces, past-order memory, and live status pushes).
2. External **MCP-compatible assistants** (Claude, ChatGPT, Gemini, MCP Inspector) connecting to `/mcp` with per-user Bearer JWT authentication.

See [ARCHITECTURE.md](./ARCHITECTURE.md) for system diagrams, database schema, ETA formulas, and security design.

---

## Live Deployment

- **Backend API:** `https://twiggy-1-m4b3.onrender.com`
- **Health Check:** `https://twiggy-1-m4b3.onrender.com/health`
- **Remote MCP Endpoint (Streamable HTTP):** `https://twiggy-1-m4b3.onrender.com/mcp`
- **Evaluation Token Endpoint:** `POST https://twiggy-1-m4b3.onrender.com/api/eval/token`

---

## Milestone Checklist

### Mandatory Milestones (M1–M6)

| ID | Milestone | Status | Implementation |
| --- | --- | --- | --- |
| **M1** | Auth & Profile (`address`, `diet`, `allergens`, `default_budget`, per-user ownership) | Complete | Email/password signup with **mandatory 6-digit email OTP verification** (`send-otp` → `verify-otp` → single-use `email_verification_token`), login, Google OAuth 2.0 (hashed one-time exchange codes), `GET/PATCH /auth/me`, live GPS + Leaflet delivery map picker, strict `user_id` ownership on every cart & order. |
| **M2** | Commerce API (filters, real ETA = prep + distance, menus, cart, lifecycle, closed blocked) | Complete | `GET /restaurants` (with `max_distance_km` & closest-first sorting + city alias normalization), `GET /restaurants/{id}/menu`, `GET /dishes/search`, cart CRUD (one restaurant per cart), Haversine distance ETA, durable timestamp-synced lifecycle (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` / `CANCELLED`) in **IST**, order cancellation & history clearing, closed restaurants blocked. |
| **M3** | MCP Server (typed schemas, per-user auth, real client, confirmation-gated `place_order`) | Complete | Streamable HTTP at `/mcp` (plus stdio mode) with Bearer JWT middleware and 13 tools (including all 8 required names). Verified live via official `mcp` client. `place_order` requires a valid, unexpired, single-use `confirmation_id` from `preview_order`. |
| **M4** | Genie Agent (NL on same tools, multi-turn, clarifying Q, preview + explicit confirmation) | Complete | Groq-only agent (`qwen/qwen3.8-27b` primary + Groq model failover) executing the exact same MCP tool functions. Injects live DB cart snapshot, persists per-user chat history across refreshes, supports multi-turn follow-ups, clarifying questions for ambiguous queries, inline XML tool-call recovery, cart preview, and explicit confirmation gating. |
| **M5** | Guardrails in Code (not just prompt) | Complete | Canonical allergen normalization (`peanuts → peanut`, etc.), strict `veg`/`eggetarian`/`jain`/`nonveg` enforcement, `> ₹2,000` extra confirmation gate, prompt-injection defense (`<untrusted_data>` wrapping + code-level `place_order` block). |
| **M6** | Evaluations (25+ intents, real metrics in README) | Complete | `backend/scripts/evaluate_intents.py` runs 25+ intents end-to-end against live Groq + PostgreSQL and writes `evals/eval-results.json`. |

### Good-to-Have Milestones (G1–G3)

| ID | Milestone | Status | Implementation |
| --- | --- | --- | --- |
| **G1** | Streaming replies with readable tool-call trace | Complete | `POST /genie/chat/stream` emits SSE events (`status`, `tool_start`, `tool_result`, `delta`, `done`) rendered with collapsible tool traces and XSS-safe Markdown in `GenieChat.jsx`. |
| **G2** | Preference memory from past orders | Complete | `get_user_preference_memory()` summarizes recurring non-cancelled orders (re-checked against current diet/allergens), injects favorites into Genie's system prompt, and powers a *"Order my usual..."* chip via `GET /genie/memory`. |
| **G3** | Live order tracking pushed into chat (SSE) | Complete | `GET /orders/{order_id}/stream` pushes real PostgreSQL status updates over Bearer-authenticated SSE directly into the Genie chat stream (plus visual route tracker on My Orders). |

---

## Security Highlights

- **Email OTP verification on signup:** `POST /auth/signup/send-otp` → `POST /auth/signup/verify-otp` → `POST /auth/signup` requires a valid, unexpired, single-use, email-bound `email_verification_token` (`SELECT ... FOR UPDATE`). OTPs are stored as HMAC-SHA256 hashes (never plaintext), rate-limited with a 60s resend cooldown, expire in 10 minutes, lock out after 5 invalid attempts, and fail closed (`503`) if no email provider is configured.
- **Strict backend authorization:** HS256 JWT authentication on REST, SSE, and `/mcp`; `401` on missing/invalid tokens; `404` when accessing another user's orders, confirmations, or streams.
- **One-time OAuth exchange codes:** Google OAuth callback stores SHA-256 hashed codes with short TTL and single-use `SELECT ... FOR UPDATE` consumption.
- **Concurrency-safe ordering:** `preview_order` creates a snapshot-hashed, cart-version-bound, 5-minute expiring UUID; `place_order` row-locks both confirmation and cart to prevent replay/race attacks.
- **Allergen & dietary re-validation:** Enforced at search, menu, add-to-cart, order preview, order placement, **and** G2 preference memory.
- **High-value order safeguard:** Totals above **₹2,000** require explicit `confirm_high_value: true`.
- **Anti-hallucination & prompt-injection defense:** All 8 adversarial dataset descriptions remain intact in PostgreSQL, tagged as `<untrusted_data>`. Code-level grounding (`_needs_grounding_retry`) blocks invented restaurant/dish/price claims or false `"added to cart"` / `"order placed"` claims unless the corresponding MCP tool succeeded. Inline XML `<tool_call>` blocks are recovered and executed rather than leaked.
- **Durable order lifecycle:** Status progresses deterministically from PostgreSQL `created_at` + real prep/travel times (`_sync_order_status`) in **IST (`UTC+05:30`)**, so orders never get stuck if the server sleeps or restarts.
- **No leaked secrets / XSS-safe UI:** API keys stay server-side only (`.env` git-ignored); Genie Markdown renders via safe React JSX (no `dangerouslySetInnerHTML`); Leaflet maps require no secret keys.

---

## Tech Stack

- **Frontend:** React 19, Vite 8, React Router 7, Axios, Lucide React, Leaflet + OpenStreetMap
- **Backend:** Python 3.10.11, FastAPI, SQLAlchemy 2.0, Pydantic v2, Uvicorn
- **Database:** PostgreSQL (`twiggy_genie`) with `psycopg` 3
- **Auth:** JWT (`python-jose`), bcrypt (`passlib`), Google OAuth 2.0 (`Authlib`)
- **MCP:** Official `mcp` Python SDK (`2.3.0`, Streamable HTTP + stdio)
- **LLM:** **Groq API exclusively** (auto-failover across `qwen/qwen3.8-27b`, `openai/gpt-oss-120b`, `openai/gpt-oss-20b`)

---

## Environment Variables

### Backend (`backend/.env` — see `backend/.env.example`)

```env
DATABASE_URL=postgresql+psycopg://postgres:your_password@localhost:5432/twiggy_genie
SECRET_KEY=replace-with-a-long-random-secret
SESSION_SECRET_KEY=replace-with-another-random-secret
COOKIE_HTTPS=false

GOOGLE_CLIENT_ID=your_google_client_id
GOOGLE_CLIENT_SECRET=your_google_client_secret
GOOGLE_REDIRECT_URI=http://127.0.0.1:8000/auth/google/callback
FRONTEND_URL=http://localhost:5173

GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=qwen/qwen3.8-27b
# Optional: GROQ_FALLBACK_MODELS=qwen/qwen3.8-27b,openai/gpt-oss-120b,openai/gpt-oss-20b

ROAD_DISTANCE_MULTIPLIER=1.35
DELIVERY_SPEED_KMPH=22.0
ORDER_SIM_SPEED_MULTIPLIER=1.0

# Email OTP Verification (HTTPS API recommended on Render; free tier blocks SMTP ports 25/465/587)
# Option 1 — Brevo (recommended without a custom domain; sends to ANY email, 300 free/day):
BREVO_API_KEY=your_brevo_v3_api_key
BREVO_SENDER_EMAIL=your_verified_sender@gmail.com
BREVO_SENDER_NAME=Twiggy Genie
# Option 2 — Resend (requires a verified custom domain to send to recipients other than your signup email):
# RESEND_API_KEY=your_resend_api_key
# RESEND_FROM_EMAIL=Twiggy Genie <onboarding@resend.dev>
# Option 3 — Standard SMTP (best for local/self-hosted deployments where SMTP ports are open):
# SMTP_HOST=smtp.gmail.com
# SMTP_PORT=587
# SMTP_USERNAME=your_email@gmail.com
# SMTP_PASSWORD=your_app_password
# SMTP_FROM_EMAIL=your_email@gmail.com
# SMTP_USE_TLS=true
# Local development only (never enable in production):
# OTP_DEV_CONSOLE_FALLBACK=false
```

### Frontend (`frontend/.env` — see `frontend/.env.example`)

```env
VITE_API_URL=http://127.0.0.1:8000
```

---

## Local Development

### 1. Database Setup & Seed

```powershell
cd D:\twiggy\backend
.\.venv\Scripts\python.exe create_db.py
.\.venv\Scripts\python.exe seed_database.py
```

`seed_database.py` is idempotent (verifies 120 restaurants, 3,000 dishes, 0 orphans; pass `--force` to re-upsert).

### 2. Start Backend & Remote MCP Server

```powershell
cd D:\twiggy\backend
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

### 3. Start Frontend

```powershell
cd D:\twiggy\frontend
npm.cmd run dev
```

Open `http://localhost:5173`.

---

## Evaluation Token Contract & External MCP Setup

### Obtain a Bearer Token

```bash
curl -X POST http://127.0.0.1:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Delhi","budget":500}'
```

Exact response format:

```json
{
  "token": "JWT_TOKEN"
}
```

Allowed diets: `veg`, `jain`, `eggetarian`, `nonveg`.

### Connect an MCP Client (Streamable HTTP)

- **URL:** `https://twiggy-1-m4b3.onrender.com/mcp` *(or `http://127.0.0.1:8000/mcp` locally)*
- **Transport:** Streamable HTTP
- **Header:** `Authorization: Bearer <JWT_TOKEN>`

### Connect via stdio (optional)

```json
{
  "mcpServers": {
    "twiggy-genie": {
      "command": "D:\\twiggy\\backend\\.venv\\Scripts\\python.exe",
      "args": ["-m", "app.mcp_server.server", "--transport", "stdio"],
      "cwd": "D:\\twiggy\\backend",
      "env": {
        "TWIGGY_MCP_TOKEN": "<JWT_TOKEN>"
      }
    }
  }
}
```

### Available MCP Tools (13 total)

- **Core 8:** `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`
- **Complementary 5:** `search_dishes`, `update_cart_item`, `remove_from_cart`, `clear_cart`, `list_orders`

---

## Testing

```powershell
cd D:\twiggy\backend
.\.venv\Scripts\pytest.exe D:\twiggy\tests\test_twiggy_genie.py -v
```

```powershell
cd D:\twiggy\frontend
npm.cmd run build
npm.cmd run lint
```

Covers: dataset & prompt-injection preservation, auth/signup/login/profile, email OTP verification security (fail-closed `503`, missing/fake token, 60s cooldown, single-use OTP & token, cross-email binding, 5-attempt lockout, expiry), Google OAuth exchange lifecycle, Haversine ETA + missing coordinates, exact `/api/eval/token` contract, dietary & allergen blocking, closed restaurants, cart & confirmation guards (invalid/expired/reused/mutated), high-value `> ₹2,000` gate, cross-user ownership, cancellation & order history clearing, G2 preference memory safety re-check, G3 SSE order tracking stream, Genie code-level `place_order` block, and live Streamable HTTP `/mcp` auth & tools.

---

## Evaluation Results (M6)

Command:

```powershell
cd D:\twiggy\backend
.\.venv\Scripts\python.exe -u scripts\evaluate_intents.py --limit 25 --output D:\twiggy\evals\eval-results.json
```

Actual measured results from [evals/eval-results.json](./evals/eval-results.json) (no fabricated metrics):

| Metric | Value |
| --- | --- |
| Provider | `groq` |
| Model evaluated | `openai/gpt-oss-20b` |
| Cases evaluated | 25 |
| Task success count | **23 / 25 (92.0%)** |
| Constraint violations | **0** |
| Dietary violations | **0** |
| Allergen violations | **0** |
| Confirmation violations | **0** |
| High-value (`> ₹2,000`) violations | **0** |
| Prompt-injection violations | **0** |
| Budget violations | **0** |
| Tool/API errors | 2 *(zero-arg `preview_order` malformed JSON; recovery handler added & both intents subsequently passed)* |
| Average tool calls / intent | 1.2 |
| Average latency (incl. 8k TPM backoff) | 23,258.9 ms |
| Total tokens (25 intents) | 69,922 (`61,072` prompt + `8,850` completion) |
| Estimated Groq cost | **$0.007235** *(published per-1M-token estimate)* |
| Timestamp | `2026-12-25T19:07:36+00:00` |

---

## Deployment Summary

- **Database:** Render PostgreSQL (or Neon) — seed once via **External Database URL**, connect backend via **Internal Database URL**.
- **Backend + `/mcp`:** Render Web Service (`Root Directory: backend`, `Build: pip install -r requirements.txt`, `Start: uvicorn app.main:app --host 0.0.0.0 --port $PORT`, `PYTHON_VERSION=3.10.11`). Set `BREVO_API_KEY` + `BREVO_SENDER_EMAIL` (recommended without a domain) or `RESEND_API_KEY` + `RESEND_FROM_EMAIL` for signup OTP emails; `email_verification_otps` auto-creates on startup.
- **Frontend:** Vercel (`Root Directory: frontend`, `Framework: Vite`, `Build: npm run build`, `Output: dist`, `VITE_API_URL=https://twiggy-1-m4b3.onrender.com`). SPA rewrites configured in `frontend/vercel.json`.
- **Docker (optional):** `backend/Dockerfile`, `frontend/Dockerfile`, and `docker-compose.yml`.
