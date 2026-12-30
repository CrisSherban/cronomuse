<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/banner-light.svg">
    <img alt="CronoMuse — Remote MCP Server for Cronometer and Meta Muse" src="assets/banner-light.svg" width="680">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/CrisSherban/cronomuse/actions/workflows/ci.yml"><img src="https://github.com/CrisSherban/cronomuse/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/CrisSherban/cronomuse/releases"><img src="https://img.shields.io/github/v/release/CrisSherban/cronomuse?sort=semver" alt="Release"></a>
  <a href="https://cronometer.com/"><img src="https://img.shields.io/badge/Cronometer-Nutrition%20Tracker-FF6733" alt="Cronometer"></a>
  <a href="https://muse.ai"><img src="https://img.shields.io/badge/Meta%20Muse-Custom%20Connector-0668E1?logo=meta&logoColor=white" alt="Meta Muse"></a>
  <a href="https://modelcontextprotocol.io/"><img src="https://img.shields.io/badge/MCP-Streamable%20HTTP-7C3AED" alt="MCP Streamable HTTP"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.14%2B-3776AB?logo=python&logoColor=white" alt="Python 3.14+"></a>
  <a href="Dockerfile"><img src="https://img.shields.io/badge/docker-amd64%20%7C%20arm64-2496ED?logo=docker&logoColor=white" alt="Docker Multi-Arch"></a>
  <a href="https://github.com/astral-sh/ruff"><img src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json" alt="Ruff"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-16A34A.svg" alt="License: MIT"></a>
</p>

**CronoMuse** is a lightweight, self-hostable Remote MCP Server (Stateless Streamable HTTP) that connects your **[Cronometer](https://cronometer.com/)** nutrition diary to **[Meta Muse](https://muse.ai)** as a Custom Connector. It requires **no browser automation**, **no Cronometer Gold subscription**, and can run **100% for free with zero cold starts**.

## Table of Contents

- [Security and Privacy](#security-and-privacy)
- [Before You Start](#before-you-start)
- [Step 1: Deploy for $0 (Zero Cold Starts)](#step-1-deploy-for-0-zero-cold-starts)
  - [Option A: Free Cloud Hosting on Render (Recommended)](#option-a-free-cloud-hosting-on-render-recommended)
  - [Option B: Free Self-Hosting with Docker and Cloudflare Tunnel](#option-b-free-self-hosting-with-docker-and-cloudflare-tunnel)
  - [Option C: Paid Zero-Maintenance Alternatives](#option-c-paid-zero-maintenance-alternatives)
- [Step 2: Verify Your Deployment](#step-2-verify-your-deployment)
- [Step 3: Connect to Meta Muse](#step-3-connect-to-meta-muse)
- [Example Muse Prompts](#example-muse-prompts)
- [Configuration and Environment Variables](#configuration-and-environment-variables)
- [Available Tools and Built-In Prompts](#available-tools-and-built-in-prompts)
- [Troubleshooting](#troubleshooting)
- [Local Development](#local-development)

---

## Security and Privacy

- **Private by design:** You deploy your own private server on your own cloud account or home machine. Your Cronometer login and Bearer token never pass through a shared third-party server.
- **Strong authentication:** Every request to `/mcp` requires a Bearer token (minimum 24 characters) verified in constant time with `hmac.compare_digest`. Only `/` (non-sensitive status page) and `GET` / `HEAD /health` are unauthenticated for cloud health checks and uptime monitors.
- **Disclaimer:** CronoMuse wraps Cronometer's unofficial mobile API via [`cronometer-api-mcp`](https://pypi.org/project/cronometer-api-mcp/) and is not affiliated with, endorsed by, or supported by Cronometer or Meta.

---

## Before You Start

Getting CronoMuse connected to Meta Muse takes **~5 minutes**, costs **$0**, and requires **no terminal or coding** when using Option A:

- [ ] A **[Cronometer](https://cronometer.com/)** account (free tier works—Gold is not required).
- [ ] A free **[Render](https://render.com/)** account (no credit card required) — *or* Docker on an always-on computer for Option B.
- [ ] A free **[UptimeRobot](https://uptimerobot.com/)** (or [cron-job.org](https://cron-job.org/)) account to keep Render awake 24/7.
- [ ] **[Meta Muse](https://muse.ai)** with Custom Connectors enabled.

---

## Step 1: Deploy for $0 (Zero Cold Starts)

### Option A: Free Cloud Hosting on Render (Recommended)

#### 1A. Launch the 1-Click Blueprint

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/CrisSherban/cronomuse)

1. Click **Deploy to Render** above and sign in (GitHub or email—no credit card required).
2. Give your Blueprint any name (e.g. `cronomuse`).

#### 1B. Fill in Your Settings

Fill in the prompted environment variables:

| Field | What to enter |
| --- | --- |
| `CRONOMETER_USERNAME` | Your Cronometer login email |
| `CRONOMETER_PASSWORD` | Your Cronometer password |
| `MCP_BEARER_TOKEN` | **Auto-generated by Render** — leave it alone! |
| `CRONOMETER_ACCOUNT_TZ` | *(Recommended)* Your local IANA timezone, e.g. `Europe/London` or `America/New_York`, so meals log on the right local date |
| `CRONOMETER_TOTP_SECRET` | Leave blank unless you use 2FA on Cronometer (if you do, paste your base32 setup key) |
| `CRONOMETER_MCP_PROFILE` | Leave as `full` (all 34 tools), or set `core` (13 lean everyday tools, faster in Muse) / `safe` (no deletes) / `read-only` |

Click **Apply** and wait ~2 minutes for Render to build the container and show **Live**.

#### 1C. Grab Your URL and Secret Token

1. Near the top of your Render service page, copy your live URL (it looks like `https://cronomuse-xxxx.onrender.com`).
2. Click the **Environment** tab in Render's left sidebar, reveal `MCP_BEARER_TOKEN`, and copy it somewhere safe (like a password manager). You will paste it into Meta Muse in Step 3.

> [!NOTE]
> Render's Free tier includes **750 free instance hours/month per workspace**—enough to keep **one** service awake 24/7 (a 31-day month is 744 hours). Avoid running a second always-on free service in the same Render workspace.

#### 1D. Keep It Awake 24/7 for Free (2-Minute Setup)

Render Free sleeps after **15 minutes of inactivity** (taking ~1 minute to wake). Prevent cold starts for free:

1. Create a free account on **[UptimeRobot](https://uptimerobot.com/)** (or [cron-job.org](https://cron-job.org/)).
2. Click **+ New Monitor** and choose **HTTP(s)**.
3. Set **URL** to `https://<your-render-url>.onrender.com/health`.
4. Set **Monitoring Interval** to **10 minutes** (or **5 minutes** on UptimeRobot's free plan).
5. Click **Create Monitor**.

`/health` accepts both `HEAD` (UptimeRobot's default) and `GET`, requires no token, never calls Cronometer, and uses negligible bandwidth (well within Render's 5 GB/month free allowance).

---

### Option B: Free Self-Hosting with Docker and Cloudflare Tunnel

Already have a Raspberry Pi, NAS, or always-on Mac/PC? Run the pre-built multi-arch image (`amd64` + `arm64`) with a free [Cloudflare Tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/) for instant HTTPS and zero router port-forwarding:

1. **Generate a Bearer token:**
   ```bash
   openssl rand -hex 32
   ```
2. **Create a free Cloudflare Tunnel:**
   - Open [Cloudflare Zero Trust](https://one.dash.cloudflare.com/) → **Networks → Tunnels → Create a tunnel** (Cloudflared).
   - Copy the tunnel token.
   - Add a **Public Hostname** (e.g. `crono.yourdomain.com`) with **Service Type** `HTTP` and **URL** `cronomuse:8000`.
3. **Configure `.env` and start CronoMuse:**
   ```bash
   cp .env.example .env
   # Edit .env with CRONOMETER_USERNAME, CRONOMETER_PASSWORD, MCP_BEARER_TOKEN, and CLOUDFLARE_TUNNEL_TOKEN
   docker compose --profile tunnel up -d
   ```

- `docker compose` pulls the pre-built image `ghcr.io/crissherban/cronomuse:latest` automatically (add `--build` if you prefer building locally from source).
- Already running Caddy, Nginx, or Traefik? Omit `--profile tunnel` (`docker compose up -d`)—CronoMuse binds strictly to `127.0.0.1:8000`.

---

### Option C: Paid Zero-Maintenance Alternatives

Prefer not to set up an UptimeRobot keep-alive monitor? Deploy the same `Dockerfile` to **Fly.io** (~$2–$3/mo) or **Railway Hobby** ($5/mo, with [railway.json](railway.json) pre-configured).

---

## Step 2: Verify Your Deployment

1. **Browser check (easiest):** Open `https://<your-deployed-url>/` in your browser. You should see the green **● Running** status page with your live `/mcp` URL and a **Copy Muse Prompt** button.
2. **Health check:** Click the `/health` link on that page—it should display `{"status":"ok"}`.

<details>
<summary>Optional: Terminal verification with <code>curl</code> or <code>smoke_test.py</code></summary>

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

To also verify authenticated `initialize`, `tools/list`, and a live Cronometer login (`get_diary_groups`):

```bash
MCP_BEARER_TOKEN="<your-token>" uv run python scripts/smoke_test.py --url https://<your-deployed-url> --verify-login
```

</details>

---

## Step 3: Connect to Meta Muse

1. Open your live CronoMuse page (`https://<your-deployed-url>/`) and click **Copy Muse Prompt**—or copy the prompt below and replace `<your-deployed-url>`:

   > "Create a Custom Connector named Cronometer for the remote MCP server at `https://<your-deployed-url>/mcp` using Streamable HTTP with Bearer token authentication in the `Authorization` header. Do not ask for the token in chat—prompt me using the Secure Credentials Store. Once connected, list the available tools and save the connector."

2. Paste the prompt into **Meta Muse** and send it.
3. When Muse opens the **Secure Credentials Store** modal, paste your `MCP_BEARER_TOKEN` (from Render's **Environment** tab or your `.env`) and save.
4. Confirm Muse lists your Cronometer tools and saves the connector—you're ready to start logging!

> [!WARNING]
> **Never paste your Bearer token into Muse chat.** Always wait for Meta Muse's **Secure Credentials Store** prompt so your secret stays out of chat history and logs.

---

## Example Muse Prompts

Try any of these once your connector is saved:

1. *"Log two scrambled eggs, 40g sourdough toast, and a flat white with whole milk for breakfast today."* *(Or snap a photo of your plate and ask Muse to estimate and log it!)*
2. *"How many calories and grams of protein do I have left today, and suggest a 400 kcal dinner to close the gap?"*
3. *"Look at yesterday's breakfast in Cronometer and log the same items for today."*
4. *"Check my micronutrient scores for the last 3 days and tell me which vitamins or minerals I'm consistently missing."*
5. *"What are my fasting stats and how long was my most recent fast?"*

---

## Configuration and Environment Variables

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

## Available Tools and Built-In Prompts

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

- **First request is slow or timed out (cold start):** On Render's Free tier, instances spin down after 15 minutes of inactivity and take ~1 minute to wake up. Confirm your free **UptimeRobot** (or `cron-job.org`) monitor is actively pinging `https://<your-render-url>.onrender.com/health` every 5–10 minutes (see **Step 1D** above).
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
