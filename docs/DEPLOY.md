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

## Vercel / free PaaS?
The Next.js frontend can run on any Node host, but the API needs the road graph in memory (measured: ~750 MB private memory) and a
PostGIS database. Free PaaS tiers usually sleep or have too little RAM. A single VM is simpler and fits the budget.
