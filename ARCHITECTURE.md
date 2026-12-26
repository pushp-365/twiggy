# Twiggy Genie — System Architecture

This document describes the architecture, data flow, milestone mapping (**M1–M6**, **G1–G3**), and security controls for **Twiggy Genie**.

---

## 1. High-Level Architecture

```mermaid
flowchart TD
    UI["React 19 + Vite Frontend (Vercel)<br/>Leaflet Map · Live Tracker · Genie Chat"]
    EXT["External MCP Clients<br/>(Claude · ChatGPT · Gemini · Inspector)"]

    subgraph API["FastAPI Backend (Render)"]
        REST["REST Routes<br/>/auth · /restaurants · /dishes · /cart · /orders · /genie · /api/eval/token"]
        SSE_CHAT["SSE Stream<br/>POST /genie/chat/stream"]
        SSE_ORDER["SSE Live Order Tracking<br/>GET /orders/{id}/stream"]
        MCP["Streamable HTTP MCP Server<br/>/mcp (Bearer JWT middleware)"]
        GENIE["Groq-Only Genie Agent<br/>qwen/qwen3.8-27b + Groq failover"]
        COMM["Shared Commerce Service Layer<br/>app/services/commerce.py"]
        GUARD["Safety & Domain Services<br/>diet.py · eta.py · preference memory"]
    end

    GROQ["Groq API (LLM Inference Only)"]
    DB[("PostgreSQL (twiggy_genie)<br/>120 restaurants · 3,000 dishes")]

    UI -->|REST + JWT| REST
    UI -->|SSE + JWT| SSE_CHAT
    UI -->|SSE + JWT| SSE_ORDER
    EXT -->|Streamable HTTP + Bearer JWT| MCP
    SSE_CHAT --> GENIE
    GENIE -->|Tool Calls| GROQ
    GENIE -->|Same MCP Tool Functions| COMM
    MCP --> COMM
    REST --> COMM
    SSE_ORDER --> COMM
    COMM --> GUARD
    COMM --> DB
```

### Single Source of Truth Principle
- FastAPI REST routes, the remote `/mcp` Streamable HTTP server, and the Groq-powered Genie agent **all call the exact same functions** in `backend/app/services/commerce.py`.
- There is **zero duplicated business logic** between REST, MCP, and Genie.

---

## 2. Repository Structure

```text
twiggy/
├── backend/
│   ├── app/
│   │   ├── auth/
│   │   │   ├── dependencies.py      # Bearer JWT FastAPI dependency
│   │   │   └── security.py          # bcrypt hashing, JWT encode, OAuth exchange codes
│   │   ├── mcp_server/
│   │   │   ├── auth.py              # ASGI Bearer JWT middleware + ContextVar user isolation
│   │   │   ├── schemas.py           # JSON-safe MCP response helpers
│   │   │   ├── server.py            # Streamable HTTP (/mcp) & stdio MCP server (13 tools)
│   │   │   └── tools/               # restaurants.py · menu.py · cart.py · orders.py
│   │   ├── models/models.py         # SQLAlchemy ORM (10 PostgreSQL tables)
│   │   ├── routes/                  # auth · restaurants · dishes · cart · orders · genie · eval
│   │   ├── schemas/                 # Pydantic v2 input/output validation schemas
│   │   ├── services/
│   │   │   ├── commerce.py          # Shared commerce logic, simulator, preference memory (G2)
│   │   │   ├── diet.py              # Dietary & canonical allergen normalization/filtering
│   │   │   ├── email_service.py     # Brevo / Resend / SMTP 6-digit OTP email delivery
│   │   │   ├── eta.py               # Haversine distance + road multiplier + speed ETA
│   │   │   └── genie.py             # Groq-only tool-calling agent + SSE streaming + guardrails
│   │   ├── database.py              # SQLAlchemy engine (auto-normalizes postgres://)
│   │   └── main.py                  # FastAPI app, CORS, Session, /mcp mount & lifespan
│   ├── data/                        # restaurants.json (120), dishes.json (3,000), intents.json (40)
│   ├── scripts/evaluate_intents.py  # End-to-end 25+ intent evaluation harness
│   ├── create_db.py                 # Creates PostgreSQL schema
│   ├── seed_database.py             # Idempotent reproducible dataset seeder
│   ├── requirements.txt             # Exact pinned production dependencies
│   ├── .python-version / runtime.txt# Python 3.10.11 pin
│   └── Dockerfile
├── frontend/
│   ├── public/images/               # Local cuisine & dish-specific photography
│   ├── src/
│   │   ├── components/
│   │   │   ├── AboutView.jsx        # Customer-focused About page & creator card
│   │   │   ├── ActivityView.jsx     # Distinct account timeline & quick stats
│   │   │   ├── Auth.jsx             # Split-screen email/password & Google OAuth + GPS signup
│   │   │   ├── CartPanel.jsx        # Bottom-right floating Cart FAB + slide-over drawer
│   │   │   ├── DeliveryMapPicker.jsx# Leaflet + OpenStreetMap interactive pin & search picker
│   │   │   ├── GenieChat.jsx        # SSE chat, Markdown renderer, persisted history, G2 & G3 live cards
│   │   │   ├── Header.jsx           # Location pill, map picker trigger, GPS button, diet/allergens
│   │   │   ├── OrdersView.jsx       # Live route tracker, 5-step icon timeline, cancel & clear history
│   │   │   ├── RestaurantCard.jsx   # Photo cards with open badge, rating, ETA & price range
│   │   │   ├── SettingsView.jsx     # Profile, device GPS, map picker, diet & allergen chips
│   │   │   ├── Sidebar.jsx          # Fixed left rail with top user profile card & custom logo
│   │   │   └── TwiggyLogo.jsx       # Reusable Twiggy Genie SVG brand mark & wordmark
│   │   ├── services/api.js          # Axios client + JWT interceptors
│   │   ├── utils/foodImages.js      # Cuisine & dish-specific local image mapper
│   │   ├── utils/location.js        # Device geolocation, Nominatim search & reverse geocode
│   │   ├── App.jsx / App.css / index.css / main.jsx
│   ├── vercel.json                  # SPA rewrite for React Router
│   └── Dockerfile
├── tests/test_twiggy_genie.py       # 13 end-to-end PostgreSQL + MCP + SSE + OTP tests
├── evals/eval-results.json          # Actual measured 25-intent evaluation report
├── docker-compose.yml               # Optional local containerized stack
├── ARCHITECTURE.md                  # This document
└── README.md                        # Setup, API, MCP, eval results & deployment guide
```

---

## 3. Database Schema (PostgreSQL — `twiggy_genie`)

| Table | Purpose | Key Constraints |
| --- | --- | --- |
| `users` | Account, Google `sub`, city, delivery address, `delivery_lat`/`lng`, `diet`, `allergens[]`, `default_budget` | Unique `email`, unique `google_sub` |
| `restaurants` | 120 restaurants across 6 cities (preserves original IDs & 8 adversarial descriptions) | PK `id` (`R001`–`R120`) |
| `dishes` | 3,000 dishes linked to restaurants | FK `restaurant_id → restaurants.id`, 0 orphans |
| `carts` | One active cart per user | Unique `user_id`, monotonic `version` |
| `cart_items` | Dish + quantity inside a cart | Unique `(cart_id, dish_id)`, single-restaurant rule |
| `orders` | Placed orders & lifecycle status | FK `user_id → users.id` |
| `order_items` | Immutable snapshot of ordered items & unit prices | FK `order_id → orders.id` |
| `order_confirmations` | Preview confirmation tokens | Unique UUID, `user_id`, `cart_version`, SHA-256 `cart_snapshot_hash`, `expires_at`, `consumed_at` |
| `google_auth_codes` | One-time hashed OAuth exchange codes | Unique `code_hash` (SHA-256), `expires_at`, `consumed_at` |
| `email_verification_otps` | Hashed signup OTP codes & single-use proof tokens | Indexed `email`, HMAC-SHA256 `otp_hash`, unique SHA-256 `verification_token_hash`, `attempts`, `expires_at`, `verified_at`, `consumed_at` |

---

## 4. Ordering & Confirmation Flow (M3 / M4 / M5)

```mermaid
sequenceDiagram
    actor U as User / External Assistant
    participant G as Genie / MCP (/mcp)
    participant C as commerce.py
    participant DB as PostgreSQL

    U->>G: "Order something spicy under ₹300, no peanuts"
    G->>C: search_dishes() [profile diet + allergens enforced]
    C->>DB: SQL filtered query (open=True, diet, ~allergens)
    DB-->>C: Safe dishes + Haversine ETA
    C-->>G: Safe options
    U->>G: "Add it to cart and preview"
    G->>C: add_to_cart() [re-validates open, diet, allergens, 1 restaurant]
    G->>C: preview_order()
    C->>DB: Insert OrderConfirmation (UUID, SHA-256 hash, version, 5m TTL)
    C-->>U: Preview (items, total, address, ETA, confirmation_id, high_value flag)
    U->>G: Explicit "Yes, place order"
    G->>C: place_order(confirmation_id, confirm_high_value)
    C->>DB: SELECT ... FOR UPDATE (lock confirmation + cart)
    C->>DB: Re-check expiry, single-use, version, hash, open, diet, allergens, >₹2000 flag
    C->>DB: Insert Order + OrderItems, consume token, clear cart, bump version
    C-->>U: Order #ID (PLACED) + start realistic ETA simulator
```

---

## 5. Distance-Based ETA & Realistic Order Simulator (M2)

- **ETA formula** (`app/services/eta.py`):
  $$\text{road\_km} = \text{haversine\_km}(\text{rest}, \text{user}) \times \text{ROAD\_DISTANCE\_MULTIPLIER (1.35)}$$
  $$\text{travel\_min} = \max\left(3,\; \left\lceil \frac{\text{road\_km}}{\text{DELIVERY\_SPEED\_KMPH (22.0)}} \times 60 \right\rceil\right)$$
  $$\text{ETA} = \text{prep\_minutes} + \text{travel\_min}$$
- If coordinates are unavailable, returns `eta_status: "unavailable"` instead of fabricating a time.
- **Nearby-first discovery**: `search_restaurants_service` supports `max_distance_km` and sorts closest-first whenever user coordinates are set, normalizing city aliases (`New Delhi → Delhi`, `Bangalore → Bengaluru`, `Bombay → Mumbai`, etc.).
- **Order lifecycle**: `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` (or `CANCELLED`).
- **Durable timestamp-based status sync (`_sync_order_status`)**: On every order read (`GET /orders`, `GET /orders/{id}`, `GET /orders/{id}/stream`, MCP `track_order` / `list_orders`, and before `cancel_order`), status is deterministically caught up from PostgreSQL `created_at` + real `prep_minutes` & `travel_minutes` and persisted back to PostgreSQL:
  - `0–30s`: `PLACED`
  - `30–50s`: `ACCEPTED`
  - `50s – (50s + prep_minutes)`: `PREPARING`
  - Next `travel_minutes` (capped at 90 min): `OUT_FOR_DELIVERY`
  - Thereafter: `DELIVERED`
- **Cloud-resilient**: Orders never stay stuck in `PLACED` or `PREPARING` even if a free-tier host (e.g. Render) sleeps, restarts, or redeploys mid-delivery.
- **IST formatting**: All serialized order timestamps (`created_at`, `updated_at`, `accepted_at`, `estimated_delivery_at`) and `estimated_delivery_time_ist` are returned in **IST (`UTC+05:30`)**, ensuring accurate times regardless of server region.

---

## 6. Good-to-Have Milestones (G1–G3)

- **G1 — Streaming Replies + Readable Tool-Call Trace**: `POST /genie/chat/stream` streams Server-Sent Events (`status`, `tool_start`, `tool_result`, `delta`, `done`). `GenieChat.jsx` renders collapsible tool traces showing real executed MCP tools and summaries.
- **G2 — Preference Memory from Past Orders**: `get_user_preference_memory()` aggregates recurring non-cancelled orders in PostgreSQL, **re-validates every dish against the user's current diet & allergen profile**, injects favorites into Genie's system prompt, and exposes `GET /genie/memory` for a one-click *"Order my usual..."* chip.
- **G3 — Live Order Tracking Pushed into Chat (SSE)**: `GET /orders/{order_id}/stream` (authenticated via `Authorization: Bearer <token>`, ownership-checked) pushes `order_update` events to `GenieChat.jsx` whenever order status transitions in PostgreSQL, automatically closing on `DELIVERED` / `CANCELLED`.

---

## 7. Security Controls Summary

1. **Authentication, Email OTP & Ownership**: Bcrypt passwords, mandatory 6-digit email OTP verification on signup (`POST /auth/signup/send-otp` → `POST /auth/signup/verify-otp` → `POST /auth/signup` with HMAC-SHA256 hashed OTP, 60s resend cooldown, 5-attempt lockout, 10m OTP TTL, 15m single-use email-bound `email_verification_token`, fail-closed `503` when no mail provider is configured), HS256 JWTs, SHA-256 single-use expiring Google OAuth exchange codes, strict `user_id` scoping on every cart, confirmation, order, delete, cancel, and SSE endpoint.
2. **Backend-Enforced Dietary & Allergen Rules**: Canonical alias normalization (`peanuts → peanut`, `tree nuts → tree_nut`, `prawns → shellfish`, `milk → dairy`, etc.) enforced at search, menu, add-to-cart, preview, order placement, and G2 preference memory.
3. **Confirmation & Concurrency Safety**: Row-level `SELECT ... FOR UPDATE` locking prevents double-spend/reuse races; confirmation UUIDs expire after 5 minutes and invalidate automatically if cart version, items, prices, or delivery address change.
4. **High-Value Order Gate**: Totals `> ₹2,000` require an extra explicit confirmation (`confirm_high_value: true`) in REST, MCP, UI checkout modal, and Genie.
5. **Prompt-Injection & Anti-Hallucination Defense**:
   - 8 adversarial restaurant descriptions are preserved untouched in PostgreSQL and wrapped in `<untrusted_data>` tags before reaching the LLM.
   - Live PostgreSQL cart snapshot is injected into every Genie turn so it never guesses cart contents from chat history, and post-turn cart reads use a fresh `SessionLocal()` for immediate sync after `place_order`.
   - Hard code-level anti-hallucination guard (`_needs_grounding_retry`) blocks replies claiming cart/order actions without tool execution or inventing dishes/prices/ratings when zero tools ran, forcing a corrective tool-calling retry.
   - Inline XML `<tool_call>` recovery parses Qwen-style inline tool tags into real guarded MCP executions instead of leaking raw XML to the UI.
   - Hard code-level check blocks `place_order` on the same turn as `preview_order` or without explicit user confirmation.
6. **Secret & Frontend Hygiene**: `GROQ_API_KEY`, `SECRET_KEY`, and `DATABASE_URL` stay strictly backend-side; `.env` files and local DB backups are git-ignored; Markdown rendering in `GenieChat.jsx` is pure React JSX (zero `dangerouslySetInnerHTML`, preventing XSS); Leaflet maps require zero secret API keys.
7. **Evaluation Token Contract**: `POST /api/eval/token` creates a fresh isolated user and returns strictly `{"token": "<JWT>"}`.
8. **Groq-Only Failover**: No non-Groq LLM providers are called; daily quota exhaustion (`RPD`/`TPD`) fails over immediately across Groq models (`qwen/qwen3.8-27b`, `openai/gpt-oss-120b`, `openai/gpt-oss-20b`).
