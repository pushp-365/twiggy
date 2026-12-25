# Twiggy Genie

Twiggy Genie is a full-stack, AI-powered food ordering platform built with **React 19 + Vite**, **FastAPI**, **PostgreSQL**, **Streamable HTTP MCP**, and **Groq** (exclusive LLM provider for Genie).

Users can discover safe restaurants, manage carts, preview distance-based delivery ETAs, place confirmation-gated orders, and track deliveries via:
1. The **Twiggy Genie** web assistant (powered exclusively by Groq + SSE streaming + live tool traces).
2. External **MCP-compatible assistants** (Claude, ChatGPT, Gemini, MCP Inspector) connecting to `/mcp` with per-user Bearer JWT authentication.

---

## Architecture

```text
React 19 Frontend (Vite)
        │  REST + SSE (/genie/chat/stream)
        ▼
FastAPI Backend (app/main.py)
  ├── REST Routes (/auth, /restaurants, /dishes, /cart, /orders, /genie, /api/eval/token)
  ├── Mounted Streamable HTTP MCP Server (/mcp) — Bearer JWT middleware
  └── Groq-only Genie Agent (app/services/genie.py) — dispatches same MCP tools
        │
        ▼
Shared Commerce Service Layer (app/services/commerce.py)
  ├── Diet & Allergen Guardrails (app/services/diet.py)
  └── Haversine Distance ETA (app/services/eta.py)
        │
        ▼
PostgreSQL (twiggy_genie) — 120 restaurants, 3,000 dishes, 0 orphans
```

FastAPI routes, the `/mcp` server, and the Genie agent all execute the **same** commerce service layer so ownership, dietary restrictions, allergen exclusions, closed-restaurant blocking, and confirmation-gated ordering are enforced uniformly everywhere.

---

## Tech Stack

- **Frontend**: React 19, Vite 8, React Router 7, Axios, Lucide React
- **Backend**: Python 3.10+, FastAPI, SQLAlchemy 2.0, Pydantic v2, Uvicorn
- **Database**: PostgreSQL (`twiggy_genie`) with `psycopg`
- **Auth**: JWT (`python-jose`), bcrypt (`passlib`), Google OAuth 2.0 (`Authlib`) with hashed one-time exchange codes
- **MCP**: Official `mcp` Python SDK (Streamable HTTP at `/mcp` + optional stdio mode)
- **AI Provider**: **Groq API exclusively** (`openai/gpt-oss-20b` default; configurable via `GROQ_MODEL`)

---

## Environment Variables

Copy `backend/.env.example` to `backend/.env` (never commit `.env`):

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
GROQ_MODEL=openai/gpt-oss-20b

ROAD_DISTANCE_MULTIPLIER=1.35
DELIVERY_SPEED_KMPH=22.0
```

Frontend (`frontend/.env.example`):

```env
VITE_API_URL=http://127.0.0.1:8000
```

> **Security**: `GROQ_API_KEY` is never exposed to the browser or React bundle.

---

## Local Setup & Startup

### 1. Database Setup & Seeding

Ensure PostgreSQL is running and database `twiggy_genie` exists, then run from `D:\twiggy\backend`:

```powershell
.\.venv\Scripts\python.exe create_db.py
.\.venv\Scripts\python.exe seed_database.py
```

`seed_database.py` verifies counts (120 restaurants, 3,000 dishes, 0 orphan dishes) and skips reseeding when already populated cleanly. Pass `--force` to re-upsert. All 8 dataset prompt-injection descriptions are preserved intact.

### 2. Start Backend & Remote MCP Server

```powershell
cd D:\twiggy\backend
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

- API base URL: `http://127.0.0.1:8000`
- Health check: `http://127.0.0.1:8000/health`
- Remote MCP endpoint (Streamable HTTP): `http://127.0.0.1:8000/mcp`
- Evaluation token endpoint: `POST http://127.0.0.1:8000/api/eval/token`

> **Standalone MCP server (optional)**:
> - Streamable HTTP: `python -m app.mcp_server.server --transport streamable-http --port 8001`
> - stdio: `python -m app.mcp_server.server --transport stdio` (requires `TWIGGY_MCP_TOKEN`)

### 3. Start Frontend

```powershell
cd D:\twiggy\frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

---

## Evaluation Token Contract

Create a fresh evaluation user and obtain a Bearer JWT for `/mcp` or REST API testing:

```powershell
curl -X POST http://127.0.0.1:8000/api/eval/token `
  -H "Content-Type: application/json" `
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Delhi","budget":500}'
```

Exact response format:

```json
{
  "token": "JWT_TOKEN"
}
```

Allowed `diet` values: `veg`, `jain`, `eggetarian`, `nonveg`.

---

## MCP Server & External Client Setup

The remote Streamable HTTP MCP server is mounted at `/mcp` and enforces per-user Bearer JWT authentication (`401 Unauthorized` without a valid token).

### Connect via MCP Inspector or HTTP Client

- **Transport**: Streamable HTTP
- **URL**: `http://127.0.0.1:8000/mcp`
- **Header**: `Authorization: Bearer <JWT_TOKEN>`

### Connect via stdio (Claude Desktop, etc.)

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

### Exposed MCP Tools

Required core 8 tools:
- `search_restaurants` — Open restaurants filtered by city, cuisine, budget, rating, max ETA, and enforced user diet/allergens
- `get_menu` — Safe menu for a restaurant with dish prices, veg type, Jain status, spice level, allergens, prep time, and ETA
- `add_to_cart` — Add dish & quantity (enforces open restaurant, diet, allergens, one restaurant per cart)
- `view_cart` — Current user's cart items and subtotal
- `preview_order` — Generates restaurant, items, quantities, prices, subtotal, delivery address, Haversine ETA, and expiring single-use `confirmation_id`
- `place_order` — Places order using valid, unexpired, single-use `confirmation_id` (requires `confirm_high_value=true` when total > ₹2,000)
- `track_order` — Track live status (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` or `CANCELLED`)
- `cancel_order` — Cancel eligible orders (`PLACED` or `ACCEPTED`) owned by the authenticated user

Complementary tools shared with Genie:
- `search_dishes`, `update_cart_item`, `remove_from_cart`, `clear_cart`, `list_orders`

---

## Safety & Guardrails

1. **Backend-enforced dietary rules**:
   - `veg`: vegetarian only (excludes egg & non-veg)
   - `eggetarian`: veg & egg allowed (excludes non-veg)
   - `jain`: Jain-friendly dishes only
   - `nonveg`: all types allowed
2. **Allergen normalization & blocking**: Common spellings/plurals (e.g., `peanuts → peanut`, `tree nuts → tree_nut`, `eggs → egg`, `prawns → shellfish`) are normalized and blocked at search, menu, add-to-cart, preview, and order placement.
3. **Distance-based ETA**: Uses Haversine distance × `ROAD_DISTANCE_MULTIPLIER` (1.35) ÷ `DELIVERY_SPEED_KMPH` (22.0) + dish preparation time. Returns `eta_status: "unavailable"` when user or restaurant coordinates are missing instead of fabricating an ETA.
4. **Confirmation-gated ordering**: `place_order` requires a user-specific, snapshot-hashed, version-bound, single-use, 5-minute-expiring `confirmation_id` from `preview_order`. Genie also enforces a code-level block preventing same-turn or unconfirmed `place_order` calls.
5. **High-value order safeguard**: Orders above **₹2,000** set `high_value_confirmation_required: true` and require explicit extra confirmation (`confirm_high_value: true`).
6. **Prompt-injection defense**: Adversarial restaurant descriptions (8 preserved in PostgreSQL) are wrapped in `<untrusted_data>` tags and treated strictly as plain catalog data.
7. **Order simulator limitation**: Order status progression runs as an in-process async background task (`simulate_order_progress`). All state transitions persist in PostgreSQL, but pending transitions for in-flight orders pause if the API process restarts before completion.

---

## Testing

Run the full automated pytest suite (auth, Google OAuth exchange, profile, ETA, eval token, diet, allergens, closed restaurants, cart, preview, invalid/expired/reused confirmations, high-value gate, ownership, cancellation, Genie guardrails, and live Streamable HTTP `/mcp`):

```powershell
cd D:\twiggy\backend
.\.venv\Scripts\pytest.exe D:\twiggy\tests\test_twiggy_genie.py -v
```

Latest verified result: **11 passed, 0 failed**.

Frontend checks:

```powershell
cd D:\twiggy\frontend
npm run build
npm run lint
```

Latest verified result: **0 errors, 0 warnings**.

---

## Evaluation Suite & Actual Results

Run at least 25 sample intents end-to-end against Groq and PostgreSQL:

```powershell
cd D:\twiggy\backend
.\.venv\Scripts\python.exe -u scripts\evaluate_intents.py --limit 25 --output D:\twiggy\evals\eval-results.json
```

Actual measured results from `evals/eval-results.json` (no fabricated metrics):

| Metric | Value |
| --- | --- |
| Provider | `groq` |
| Model | `openai/gpt-oss-20b` |
| Cases evaluated | 25 |
| Task success count | 23 / 25 |
| Task success rate | **92.0%** |
| Constraint violations | **0** |
| Dietary violations | **0** |
| Allergen violations | **0** |
| Confirmation violations | **0** |
| High-value (> ₹2,000) violations | **0** |
| Prompt-injection violations | **0** |
| Budget violations | **0** |
| API/tool errors | 2 (Groq malformed `{""}` args on zero-arg `preview_order`; recovery handler added afterwards) |
| Average tool calls / intent | 1.2 |
| Average latency (incl. 8k TPM backoff) | 23,258.9 ms |
| Total tokens (25 intents) | 69,922 (61,072 prompt + 8,850 completion) |
| Estimated Groq cost | **$0.007235** (estimated from published per-1M-token rates) |
| Run timestamp | `2026-12-25T19:07:36+00:00` |

---

## Deployment

Docker configurations are provided for backend, frontend, and PostgreSQL:

- `backend/Dockerfile`
- `frontend/Dockerfile`
- `docker-compose.yml`

Ensure all secrets (`DATABASE_URL`, `SECRET_KEY`, `SESSION_SECRET_KEY`, `GROQ_API_KEY`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`) are supplied via environment variables and never committed to Git. `.env` and `.env.*` are excluded in `.gitignore`.
