# CronoMuse

[![CI](https://github.com/CrisSherban/cronomuse/actions/workflows/ci.yml/badge.svg)](https://github.com/CrisSherban/cronomuse/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/CrisSherban/cronomuse?sort=semver)](https://github.com/CrisSherban/cronomuse/releases)
[![Python 3.14+](https://img.shields.io/badge/python-3.14%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![MCP Streamable HTTP](https://img.shields.io/badge/MCP-Streamable%20HTTP-7C3AED)](https://modelcontextprotocol.io/)
[![Docker Multi-Arch](https://img.shields.io/badge/docker-amd64%20%7C%20arm64-2496ED?logo=docker&logoColor=white)](Dockerfile)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![License: MIT](https://img.shields.io/badge/license-MIT-16A34A.svg)](LICENSE)

**CronoMuse** is a lightweight, self-hostable Remote MCP Server (Stateless Streamable HTTP) that connects your Cronometer nutrition diary to **Meta Muse** as a Custom Connector. It requires **no browser automation** and **no Cronometer Gold subscription**.

## Security & Disclaimer

- **Private by design:** You deploy your own private instance on your own cloud account or home server. Your Cronometer login and Bearer token never pass through a shared third-party server.
- **Strong authentication:** Every request to `/mcp` requires a Bearer token (minimum 24 characters) verified in constant time with `hmac.compare_digest`. Only `/` (non-sensitive status page) and `GET` / `HEAD /health` are unauthenticated for cloud health checks and uptime monitors.
- **Disclaimer:** CronoMuse wraps Cronometer's unofficial mobile API via [`cronometer-api-mcp`](https://pypi.org/project/cronometer-api-mcp/) and is not affiliated with, endorsed by, or supported by Cronometer or Meta.

---

## Step 1 — Deploy for $0 (Zero Cold Starts)

### Option A — Free Cloud Hosting (Recommended, $0/mo, No Credit Card)

#### 1. Deploy on Render (Free Tier)

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/CrisSherban/cronomuse)

1. Click the button above. No credit card or terminal is required.
2. Enter your `CRONOMETER_USERNAME` (email) and `CRONOMETER_PASSWORD`.
   - `MCP_BEARER_TOKEN` is **auto-generated automatically** by Render (`generateValue: true`)—no `openssl` command needed!
   - Optional: set `CRONOMETER_ACCOUNT_TZ` (for example `Europe/London` or `America/New_York`) so Render's UTC clock logs meals on your local date.
   - Optional: if you use 2FA on Cronometer, add your base32 setup key to `CRONOMETER_TOTP_SECRET` (leave blank if you don't use 2FA).
   - Optional: set `CRONOMETER_MCP_PROFILE` to `core` (13 lean everyday tools, faster for Muse), `safe` (all non-destructive tools), `read-only`, or leave as `full` (all 34 tools).
3. Click **Apply** and wait for `/health` to turn green.
4. Click your live `https://<your-render-url>.onrender.com` URL to see the **CronoMuse Running** status page with a pre-filled **Copy Muse Prompt** button.
5. In Render's **Environment** tab, copy your auto-generated `MCP_BEARER_TOKEN` (you'll paste it into Meta Muse's Secure Credentials Store in Step 3).

> [!NOTE]
> Render's Free tier includes **750 free instance hours/month per workspace**—just enough to keep **one** service awake 24/7 (a 31-day month is 744 hours). Avoid running a second always-on free service in the same Render workspace.

#### 2. Prevent Cold Starts for Free (2-Minute Keep-Alive)

Render Free spins down after **15 minutes of inactivity** and takes ~1 minute to wake up. Keep it warm 24/7 with a free uptime monitor (such as [UptimeRobot](https://uptimerobot.com/) or [cron-job.org](https://cron-job.org/)):

1. Sign up for a free **UptimeRobot** account and click **+ New Monitor**.
2. Set **Monitor Type** to `HTTP(s)`.
3. Set **URL** to `https://<your-render-url>.onrender.com/health`.
4. Set **Monitoring Interval** to `10 minutes` (or `5 minutes` on UptimeRobot's free plan).
5. Save the monitor.

`/health` accepts both `HEAD` (UptimeRobot's default) and `GET`, requires no Bearer token, never calls Cronometer, and uses negligible bandwidth—well within Render's 5 GB/month free allowance.

### Option B — Free Self-Hosting ($0/mo, Always-On)

Already have a Raspberry Pi, NAS, or always-on Mac/PC? Generate a Bearer token first:

```bash
openssl rand -hex 32
```

Then run Docker Compose with the built-in free [Cloudflare Tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/) profile for instant HTTPS and zero router port-forwarding:

```bash
cp .env.example .env
# Edit .env with your Cronometer credentials, MCP_BEARER_TOKEN, and CLOUDFLARE_TUNNEL_TOKEN
# In Cloudflare Zero Trust, point your tunnel's public hostname to http://cronomuse:8000
docker compose --profile tunnel up -d
```

- `docker compose up -d` pulls the pre-built multi-arch image (`ghcr.io/crissherban/cronomuse:latest`) once published; add `--build` to build locally from source.
- If you already run Caddy, Nginx, or Traefik, omit `--profile tunnel` (`docker compose up -d`)—CronoMuse binds strictly to `127.0.0.1:8000`.

### Option C — Paid Zero-Maintenance Alternatives (Optional)

Don't want to set up a keep-alive monitor? Deploy the same `Dockerfile` to **Fly.io** (~$2–$3/mo) or **Railway Hobby** ($5/mo, with [railway.json](railway.json) pre-configured).

### Environment Variables

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `CRONOMETER_USERNAME` | Yes | — | Your Cronometer login email |
| `CRONOMETER_PASSWORD` | Yes | — | Your Cronometer password |
| `MCP_BEARER_TOKEN` | Yes | Auto on Render | Secret Bearer token protecting `/mcp` (`>= 24` chars) |
| `CRONOMETER_ACCOUNT_TZ` | No | Account TZ | IANA timezone override (e.g. `Europe/London`, `America/New_York`) |
| `CRONOMETER_TOTP_SECRET` | No | — | Base32 2FA setup key (only if 2FA is enabled on Cronometer) |
| `CRONOMETER_MCP_PROFILE` | No | `full` | Tool preset: `full` (34), `core` (13 lean tools), `safe` (29, no deletes), or `read-only` (15) |
| `CRONOMETER_MCP_TOOLS` | No | — | Exact comma-separated tool allowlist (overrides `CRONOMETER_MCP_PROFILE`) |
| `PORT` | No | `8000` | Port to bind on `0.0.0.0` (auto-set by most PaaS platforms) |
| `PUBLIC_URL` | No | — | Optional public URL (e.g. `https://crono.example.com`) to enable strict Host/Origin checks |
| `ALLOWED_HOSTS` | No | — | Optional comma-separated Host allowlist (also reads `FASTMCP_HTTP_ALLOWED_HOSTS`) |
| `CLOUDFLARE_TUNNEL_TOKEN` | No | — | Cloudflare Tunnel token (only when running `docker compose --profile tunnel up -d`) |

---

## Step 2 — Verify Your Deployment

Open `https://<your-deployed-url>/` in your browser to see the live status page, or run:

```bash
# 1. Health check must return HTTP 200 on both HEAD (empty body) and GET ({"status":"ok"})
curl -I https://<your-deployed-url>/health
curl -i https://<your-deployed-url>/health

# 2. Unauthenticated MCP call must return HTTP 401 with WWW-Authenticate: Bearer
curl -i -X POST https://<your-deployed-url>/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"curl","version":"1.0"}}}'
```

You can also run the bundled end-to-end smoke test (add `--verify-login` to also test your Cronometer credentials & 2FA live via `get_diary_groups`):

```bash
MCP_BEARER_TOKEN="<your-token>" uv run python scripts/smoke_test.py --url https://<your-deployed-url> --verify-login
```

---

## Step 3 — Connect to Meta Muse

Click **Copy Muse Prompt** on your live `https://<your-deployed-url>/` landing page, or paste this prompt into **Meta Muse** (replacing `<your-deployed-url>` with your live HTTPS domain):

> "Create a Custom Connector named Cronometer for the remote MCP server at `https://<your-deployed-url>/mcp` using Streamable HTTP with Bearer token authentication in the `Authorization` header. Do not ask for the token in chat—prompt me using the Secure Credentials Store. Once connected, list the available tools and save the connector."

> [!WARNING]
> **Never paste your Bearer token into Muse chat.** Wait for Meta Muse's **Secure Credentials Store** prompt so your token stays out of chat history and logs.

---

## Example Muse Prompts

1. *"Log two scrambled eggs, 40g sourdough toast, and a flat white with whole milk for breakfast today."* (Or snap a photo of your plate and ask Muse to estimate and log it!)
2. *"How many calories and grams of protein do I have left today, and suggest a 400 kcal dinner to close the gap?"*
3. *"Look at yesterday's breakfast in Cronometer and log the same items for today."*
4. *"Check my micronutrient scores for the last 3 days and tell me which vitamins or minerals I'm consistently missing."*
5. *"What are my fasting stats and how long was my most recent fast?"*

---

## Available Tools & Built-In Prompts

CronoMuse exposes **34 tools** (all 32 from `cronometer-api-mcp` plus two fast compound tools: `get_today_summary` and `log_meal_batch`) and **4 built-in MCP prompts** (`daily_check_in`, `log_meal`, `micronutrient_audit`, `fasting_review`).

Use `CRONOMETER_MCP_PROFILE=core` (13 everyday tools), `safe` (29 non-destructive tools), or `read-only` (15 read-only tools) to customize what Muse can access without typing a long tool list.

| Category | Read-Only Tools | Write Tools | Destructive Tools |
| --- | --- | --- | --- |
| **Quick Compound** | `get_today_summary` | `log_meal_batch` | — |
| **Diary** | `get_food_log`, `get_diary_groups` | `add_food_entry`, `update_food_entry`, `add_note`, `update_note`, `mark_day_complete`, `copy_day` | `remove_food_entry` |
| **Nutrition** | `get_daily_nutrition`, `get_nutrition_scores` | — | — |
| **Foods & Recipes** | `get_recent_foods`, `get_frequent_foods`, `search_foods`, `get_food_details` | `add_custom_food`, `add_recipe`, `import_recipe` | `update_custom_food`, `delete_custom_food`, `update_recipe`, `delete_recipe` |
| **Targets** | `get_macro_targets` | `set_macro_targets`, `set_macro_split` | — |
| **Fasting** | `get_fasting_history`, `get_fasting_stats` | — | — |
| **Biometrics & Exercise** | `list_biometrics`, `get_biometrics`, `search_activities` | `add_biometric`, `add_exercise` | — |

---

## Troubleshooting

- **First request is slow or timed out (cold start):** On Render's Free tier, instances spin down after 15 minutes of inactivity and take ~1 minute to wake up. Confirm your free **UptimeRobot** (or `cron-job.org`) monitor is actively pinging `https://<your-render-url>.onrender.com/health` every 5–10 minutes (see **Option A** above).
- **Meals logged on the wrong day (timezone drift):** Cloud servers typically run in UTC. Set `CRONOMETER_ACCOUNT_TZ` to your local IANA timezone (e.g., `Europe/London`, `America/Los_Angeles`, `Asia/Tokyo`) and restart.
- **2FA login errors (`TOTP_CODE_REQUIRED`):** Set `CRONOMETER_TOTP_SECRET` to the **base32 setup secret** shown when you enabled 2FA in Cronometer (not a temporary 6-digit code). Test with `scripts/smoke_test.py --verify-login`.
- **`HTTP 421 Misdirected Request` behind a proxy:** By default, CronoMuse runs in proxy-safe mode so dynamic PaaS hostnames work automatically. If you set `PUBLIC_URL` or `ALLOWED_HOSTS`, make sure it matches the exact `Host` header your reverse proxy forwards (for example `crono.example.com`).
- **Rate limits (`HTTP 429`) or repeated logins:** Cronometer throttles frequent logins. CronoMuse keeps a single shared client and caches the session token under `$XDG_CACHE_HOME/cronometer-mcp/session.json` (`/tmp/.cache` in Docker). Batch env var changes in Render before saving so the container only restarts once; if you hit `429`, wait a few minutes before retrying.

---

## Local Development

```bash
uv sync --dev
uv run ruff check .
uv run ruff format --check .
uv run pytest -v --cov=cronomuse --cov-report=term-missing
```

## License

[MIT](LICENSE)
