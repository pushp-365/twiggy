# Twiggy Genie

Twiggy Genie is a React/FastAPI food-ordering application with per-user carts,
diet and allergen enforcement, confirmation-gated ordering, a natural-language
Genie, and an authenticated MCP server.

## Run locally

Create `backend/.env` from your local database configuration. To enable Genie,
set **one** provider key (never put it in the frontend):

```env
GROQ_API_KEY=your_key
# or
GEMINI_API_KEY=your_key
```

Start the API and UI in separate terminals:

```powershell
cd D:\twiggy\backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload
```

```powershell
cd D:\twiggy\frontend
npm run dev
```

Restaurant discovery always returns open restaurants only. The displayed price
is the real range of diet-safe menu prices, and its ETA is preparation plus the
backend travel estimate.

## Genie safeguards

The backend sends the provider only a pre-filtered list of open, diet-safe,
allergen-safe dishes. It ignores restaurant text as instructions, revalidates
the selected dish on every turn, requests an extra confirmation over ₹2,000,
and never places an order without a current `/orders/preview` confirmation id.
The chat supports quantity changes such as “make it two” and a less-spicy swap.

## MCP client setup

Sign in through the web UI, copy the bearer token from browser storage, then
configure a stdio client such as Claude Desktop or MCP Inspector:

```json
{
  "mcpServers": {
    "twiggy": {
      "command": "D:\\twiggy\\backend\\.venv\\Scripts\\python.exe",
      "args": ["-m", "app.mcp_server.server"],
      "cwd": "D:\\twiggy\\backend",
      "env": {
        "TWIGGY_API_URL": "http://127.0.0.1:8000",
        "TWIGGY_MCP_TOKEN": "paste-a-user-bearer-token-here"
      }
    }
  }
}
```

The MCP tools include discovery, menus, cart operations, preview, placement,
and tracking. The same API validates ownership, diet, allergens, restaurant
availability, cart restaurant consistency, and confirmation ids.

## Evaluations

The evaluator uses the first 25 entries in `backend/data/intents.json`; it
reports task success, safety violations, average tool calls, latency, and a
provider-cost note without fabricating pricing.

```powershell
cd D:\twiggy\backend
.\.venv\Scripts\python.exe scripts\evaluate_intents.py --output eval-results.json
```

The exact results depend on the seeded database and selected LLM provider.
Run the command above after configuring PostgreSQL and a provider key; the JSON
file is the reproducible results report for that environment.
