# Deployment guide (within PKR 10,000)

The cheapest robust option is **one small Linux VM running `docker compose`** with Caddy for HTTPS.

| Item | Free / cheap option | Cost |
|---|---|---|
| VM | Oracle Cloud "Always Free" Ampere VM (up to 4 cores / 24 GB) **or** any 2 GB VPS (~PKR 1,500–2,500/month) | 0–2,500 /month |
| Domain | Free subdomain (e.g. DuckDNS) or a `.pk`/`.com` domain | 0–3,500 /year |
| HTTPS | Caddy (automatic Let's Encrypt) | 0 |
| Rain data | Open-Meteo (free, non-commercial) | 0 |
| Email alerts | Gmail app password / Brevo free tier | 0 |
| Telegram alerts | Telegram bot | 0 |
| SMS | Not included (paid per message). Plug-in interface ready | – |

## Steps (Ubuntu 22.04/24.04 VM)
1. Create the VM. Open ports 80 and 443 in the cloud firewall **and** in `ufw`. Do **not** open 5432 or 8020.
2. Install Docker: `curl -fsSL https://get.docker.com | sh`, then `sudo usermod -aG docker $USER` and log in again.
3. Copy the project, including `data/murree/*`, `data/raw/osm/murree_drive.graphml`, `results/model_status.json`,
   `data/features/murree/susceptibility.tif` (or run `run_pipeline` on the VM: Linux needs the same Python packages).
4. `cp .env.example .env` and set strong values for `LSG_SECRET_KEY` (`openssl rand -hex 32`), `POSTGRES_PASSWORD`
   and `LSG_ADMIN_PASSWORD`. Set `LSG_CORS_ORIGINS=https://your.domain`.
5. Add Caddy in front. Create `Caddyfile`:
   ```
   your.domain {
     encode gzip
     reverse_proxy web:3000
   }
   ```
   and add to `docker-compose.yml`:
   ```yaml
     caddy:
       image: caddy:2
       ports: ["80:80", "443:443"]
       volumes: ["./Caddyfile:/etc/caddy/Caddyfile", "caddy_data:/data"]
       depends_on: [web]
   ```
   (add `caddy_data:` under `volumes:`). Change the `web` service's `ports` to `expose: ["3000"]` so only Caddy is public.
6. `docker compose up -d --build`, then check `docker compose logs -f api`.
7. Log in as admin, open **Admin → Users**, and give the labelling team the `labeller` role.

## Operations
- **Backups (daily cron):**
  `docker compose exec -T db pg_dump -U lsg landslideguard | gzip > backup_$(date +%F).sql.gz`
  Keep 14 days and copy them off the VM. Back up the `uploads` volume too.
- **Updating data:** re-run the pipeline, copy the new `road_segments.geojson` / `model_status.json`,
  then Admin → "Reload pipeline data" (or restart `api`).
- **Logs:** the audit log is in the database (Admin → Audit log). Container logs: `docker compose logs`.
- **Security checklist:** strong secrets; ports 5432/8020 closed; HTTPS only; OS updates
  (`unattended-upgrades`); keep the disclaimer banner visible; rotate the admin password after the viva.

## Vercel (free Hobby plan): live now

Live: **https://landslideguard-murree.vercel.app** (web) and **https://landslideguard-api.vercel.app** (API).
Deployed on 2026-12-24 from this repository with the Vercel CLI, as two projects:

| Project | Root | What |
|---|---|---|
| `landslideguard-murree` | `web/` | Next.js. `API_URL` (production env, read at **build** time) points `/api/*` at the API project. |
| `landslideguard-api` | repo root | FastAPI as one Python function. `pyproject.toml` (`[tool.vercel] entrypoint`), `vercel.json`, `.vercelignore`. |

What makes the API fit a serverless function (2 GB RAM, 300 s, 4.5 MB request body):
- **No osmnx/geopandas at runtime.** `scripts/export_route_graph.py` writes the OSM drive graph with
  osmnx speeds/times to `data/deploy/route_graph.json.gz` (3.6 MB). It loads in about 2 s instead of 24 s and gives
  identical routes (checked on two Murree routes).
- **Segment snapshot.** `scripts/build_deploy_data.py` writes `data/deploy/segments_cache.json.gz` (6.1 MB).
  The API uses it only if its fingerprint (count, id range, summed susceptibility) matches the database;
  otherwise it reads the database (about 12 s for 54,639 segments).
- **Closures are read from the database on every map/route request**, so separate instances agree.
- **Photos are stored in the database** (`photos` table), not on disk. `LSG_MAX_UPLOAD_MB=4`.
- The rate limiter is in memory, **per instance**: on serverless it is weaker than on one VM.

### Database: Neon Postgres (free), connected 2026-12-24
Neon project `little-dew-13923055` (org `org-falling-brook-17432829`, AWS US East 2 Ohio, branch `production`),
linked with `neon init --agent claude-code`. Its connection strings are in the local, git-ignored `.env.local`.
The pooled `DATABASE_URL` is set on the `landslideguard-api` project; the API normalises `postgres://` URLs itself.
Segments were seeded once from the PC (`scripts/build_deploy_data.py --database-url <DATABASE_URL_UNPOOLED>`,
54,639 rows in 62 s), which also rewrote the snapshot to match Neon.

Startup on PostgreSQL holds a transaction-level advisory lock while it creates tables, the admin and seed
data, because several serverless instances can start at the same moment (this crashed the first Neon deploy).

Without any `DATABASE_URL` the API falls back to a copy of `data/deploy/seed.sqlite` in `/tmp`, which is
**temporary**, and the site shows a red banner.

### Git deployments
Both Vercel projects are connected to the GitHub repo, so every push to `main` redeploys them. The web project
must have **Root Directory = `web`** (set 2026-12-24; before that, a push built the Python API into the web
project and the site returned 500).

### Environment variables (API project, production)
`LSG_SECRET_KEY` (random, 48 bytes), `LSG_ADMIN_EMAIL`, `LSG_ADMIN_PASSWORD` (random; kept only in the
local, git-ignored `.env.deploy`), `LSG_MAX_UPLOAD_MB=4`, `LSG_AUTO_SEED_SEGMENTS=false`. On Vercel the API
refuses to start with the development secret.

### Redeploying after changes
```bat
.venv\Scripts\python scripts\export_route_graph.py     & rem only if the OSM graph changed
.venv\Scripts\python scripts\build_deploy_data.py      & rem only if road_segments.geojson changed
vercel deploy --prod                                      & rem API, from the repo root
cd web && vercel deploy --prod                            & rem web
```
