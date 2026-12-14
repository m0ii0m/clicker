# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

"Pixel City" — an idle/clicker city-builder. Three tiers: Vue 3 + Vite frontend (served by nginx), Flask backend, Redis storage. Everything written in the repo is in English (code comments, docs, commits, PRs); only the UI strings shown to players are in French.

Originally a school DevOps project (Kubernetes on Minikube, then K3s on AWS EC2 via OpenTofu); that infrastructure was removed and the app now runs with Docker Compose on a personal server. The `DEV_LABS_1_2_3` and `DEV_LABS_4_5_6` branches hold the course labs and are kept on purpose: never delete them or merge them into `main`.

Workflow: `main` is protected, every change goes through a `<type>/<topic>` branch and a squash-merged PR whose title follows Conventional Commits (checked by CI). Merging to `main` deploys.

## Commands

Full stack on http://localhost:8080 (a dev Traefik routes `/api` to the backend and the rest to the frontend, like on the server; no other port is published):
```bash
mkdir -p .docker-data/redis && sudo chown -R 996:111 .docker-data   # once, before the first up (Redis runs as 996:111)
docker compose up -d --build
docker compose down
```
`docker-compose.yml` (local, builds from source) and `docker-compose.prod.yml` (server: Docker Hub images, Traefik on the external `web` network, `clicker.moiiom.fr`, data under `/mnt/Stockage1/...`) are twins: same services, container names, internal ports, env vars, mount paths and log rotation (`x-logging` anchor: json-file, 3 × 10 MB per container). Any change goes into both.

Backend tests need a **real Redis** on `REDIS_HOST` (default `localhost:6379`) — nothing is mocked, and `redis_service` connects at import time:
```bash
docker run -d -p 6379:6379 redis:alpine   # if no Redis running
cd backend && pip install -r requirements-dev.txt   # requirements.txt (pinned) + pytest
pytest                                     # all tests
pytest tests/test_app.py::test_save_and_load   # single test
```
The `client` fixture disables rate limiting (`create_app({'RATELIMIT_ENABLED': False})`); `limited_client` enables it with `memory://` storage and `PROXY_COUNT=2`.

Frontend:
```bash
cd frontend && npm install
npm run dev      # Vite dev server
npm run build
```
There is no lint setup and no frontend tests. The Docker build uses `npm ci`, so `package-lock.json` must be committed in sync with `package.json`. The frontend always calls the API on its own origin (`/api`): `vite.config.js` proxies it to `localhost:5000` under `npm run dev` (start the backend separately), and in Docker Traefik routes `/api` straight to the backend (`frontend/nginx.conf` only serves the static build, on port 8080: the image is `nginx-unprivileged`, so not root; it also sets the security headers, including a CSP that whitelists Google Fonts and placehold.co: update it if you add an external resource). The backend image runs as an unprivileged `app` user. The backend has no CORS.

## Architecture

**Game logic lives entirely in the frontend.** The backend is a dumb per-user JSON store: `GET /api/state`, `POST /api/save`, `DELETE /api/reset`, all keyed by the `X-User-ID` header and stored in Redis as `game:{user_id}` with a 30-day TTL (`backend/config.py`). Saves go through `services/validation.py` (`clean_state`): shape and type checks only, unknown fields are dropped, but nothing checks game rules (costs, plausible gains). `X-User-ID` must match `[A-Za-z0-9_-]{1,64}`, request bodies are capped by `MAX_CONTENT_LENGTH`, and each route is rate-limited per client IP (`RATE_LIMITS` in `config.py`, copied into `app.config` so tests can override it; Flask-Limiter with Redis storage shared by the gunicorn workers, JSON 429). IPv6 clients are grouped by /64 (`client_key` in `services/limiter.py`). Creating a save for an unknown ID has its own stricter `new_save` limit per IP, plus a global `new_save_global` budget for all clients (constant key, `deduct_when` so only saves actually created count, warning logged on breach), since that is what grows Redis. Because every save refreshes the 30-day TTL, those limits don't bound the number of live saves, so `save_state` also refuses a new save (JSON 503, warning logged, no `new_save_global` deduction) once `DBSIZE` reaches `MAX_DB_KEYS` (env var, default 60000, set in both compose files; ~160 MB worst case). Flask-Limiter stores its counters in Redis DB 1 so that `DBSIZE` on DB 0 only counts `game:*` keys; Redis is also capped (`maxmemory 256mb`, `noeviction` in both compose files), so when full, saves get a JSON 503 (`RedisError` handler) while loads keep working (`swallow_errors=True` on the limiter, which also means a bug in the key function fails open silently). The client IP comes from `X-Forwarded-For` through werkzeug `ProxyFix`, trusting `PROXY_COUNT` proxies (env var: 1 locally for the dev Traefik, 2 on the server for NAS + Traefik, 0 by default). On save it stamps `last_saved` (server time); on load it strips it and returns `offline_seconds`, which the client turns into offline production (`OFFLINE_CONFIG`).

Backend layout: `app.py` (`create_app(test_config=None)` factory, used by tests and by gunicorn in the Docker image: `app:create_app()`, 2 gevent workers so slow clients can't tie up the backend, since Traefik doesn't buffer requests) → `routes/game.py` blueprint → `services/validation.py` + `services/limiter.py` + `services/redis_service.py` singleton. `python app.py` runs the Flask dev server, for local use only.

Frontend (`frontend/src`):
- `config/upgrades.js`, `config/bonuses.js`, `config/gameConfig.js` — data-driven game balance. Upgrades are `type: 'passive'` (`rateBonus`, per-second growth) or `type: 'click'` (`clickBonus`). Bonuses are one-time purchases whose `type` (`combo_max`, `combo_decay`, `combo_growth`, `click_multiplier`, `zone_multiplier` + `target`) is interpreted in `useGameState.js` (and `zone_multiplier` also in `useCityVisuals.js`). Adding a new bonus `type` requires adding its handling there.
- `composables/useGameState.js` — the core: reactive state, computed click power / growth rate / combo, purchase actions, and the timers (production tick based on real elapsed time, 100ms combo decay, periodic autosave). Saving rules: nothing is saved until the first `loadGame()` succeeds (`isLoaded`), all saves and the reset go through a serialized promise queue (`saveQueue`) so they can't land out of order, clicks use a debounced save, purchases save immediately, and a `keepalive` save is sent when the tab is hidden. Timings live in `SAVE_CONFIG` (`config/gameConfig.js`).
- `composables/useApi.js` — fetch wrapper; generates (128-bit `crypto.getRandomValues`, works without HTTPS) and persists the user ID in `localStorage` (`pixel_city_user_id`).
- `composables/useSaveManager.js` — file export/import, base64-encoded and signed with a simple hash salted by `VITE_SECRET_SALT` (baked in at build time via Docker build arg; see `.env.example`).
- `composables/useCityVisuals.js` — maps upgrade counts to sprites for `IsoScene.vue` via `SPRITE_MAP` (paths under `public/assets/`), capped at `VISUAL_CONFIG.MAX_SPRITES_PER_ZONE` per zone. New passive upgrades need a sprite entry here to appear in the scene.
- `App.vue` wires the composables to `GamePanel`, `BonusPanel`, `IsoScene`, `FooterActions`.

Save-format quirks: the field for population is named `trombones` (legacy from a paperclip clicker). Server saves and file exports contain `trombones`, `upgrades`, `bonuses`; the production rate is always derived, never trusted from a save. `trombones` may be fractional (real-time production tick); the UI floors it for display.

## CI/CD

`.github/workflows/ci.yml` is the only workflow, on pull requests to `main`, pushes to `main` (except docs-only changes) and `workflow_dispatch`. Jobs: `pr-title` (shared workflow from `m0ii0m/.github`, PRs only), `checks` (backend pytest against a Redis service), `image-backend` / `image-frontend` (shared `docker-image.yml`: build only on PRs; on `main`, push `m0ii0m69/clicker-backend` / `m0ii0m69/clicker-frontend`, `linux/amd64`, tags `latest` and the commit SHA, OCI label `org.opencontainers.image.revision`, in the `production` environment), and `CI ok`, the only check required by the `main` ruleset. Never rewrite a build/push or copy a shared workflow here; shared workflows and actions are pinned by full SHA with a `# vX.Y.Z` comment and bumped by Dependabot (`.github/dependabot.yml`: pip, npm, docker, github-actions). `DOCKER_USERNAME` / `DOCKER_PASSWORD` are secrets of the `production` environment; `VITE_SECRET_SALT` is a repository variable (`vars`), not a secret, since it ends up in the JS bundle. There is no deploy step and no approval: the server pulls `latest` within 5 minutes, so merging is deploying.

Dockerfile base images are pinned to exact version tags (no `latest`, `alpine`, `stable-alpine` or bare majors), multi-stage, non-root.
