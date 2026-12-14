# Pixel City

An idle/clicker city builder: click to grow your population, buy buildings that produce on their own, unlock bonuses and watch the isometric city fill up. Progress is saved on the server and keeps producing while you are away.

Live at **https://clicker.moiiom.fr**.

## Origin

Pixel City started as a school DevOps project: a three-tier web app (Vue frontend, Flask backend, Redis) used as the target of a CI/CD pipeline. It was first deployed on Kubernetes, locally with Minikube, then on K3s running on an AWS EC2 instance provisioned with OpenTofu; GitHub Actions ran the tests, pushed the images to Docker Hub and applied the Kubernetes manifests to the cluster.

After the course, the AWS infrastructure, the Kubernetes manifests and the OpenTofu code were removed. The app now runs with Docker Compose on a personal server behind Traefik, and the game itself has kept evolving (bonuses, offline progress, rate limiting, save validation).

The course labs (EC2 with Bash, Ansible, Packer and OpenTofu, Docker, automated tests, Lambda) are kept on the `DEV_LABS_1_2_3` and `DEV_LABS_4_5_6` branches.

## Stack

- **Frontend**: Vue 3 + Vite, served by nginx. All the game logic lives here.
- **Backend**: Flask (gunicorn + gevent), a per-player JSON store: `GET /api/state`, `POST /api/save`, `DELETE /api/reset`, keyed by the `X-User-ID` header, rate-limited per client IP.
- **Storage**: Redis, saves expire after 30 days without activity.

## Run locally

Requires Docker with Compose.

```bash
cp .env.example .env
mkdir -p .docker-data/redis && sudo chown -R 996:111 .docker-data   # once, Redis runs as 996:111
docker compose up --build
```

The game is on http://localhost:8080 (a local Traefik routes `/api` to the backend and the rest to the frontend).

Without Docker:

```bash
docker run -d -p 6379:6379 redis:alpine
(cd backend && pip install -r requirements-dev.txt && python app.py)   # Flask dev server on port 5000
(cd frontend && npm install && npm run dev)                            # in another terminal; proxies /api to port 5000
```

## Configuration

| Variable | Where | Purpose |
|---|---|---|
| `VITE_SECRET_SALT` | `.env` (build argument of the frontend image) | Salt used to sign exported save files. Changing it invalidates existing exports. It ends up in the JS bundle, so it is not a secret. |
| `REDIS_HOST`, `REDIS_PORT` | backend | Redis address (default `localhost:6379`). |
| `PROXY_COUNT` | backend | Number of reverse proxies trusted for `X-Forwarded-For` (1 locally, 2 on the server). |
| `MAX_DB_KEYS` | backend | Maximum number of saves in Redis before new ones are refused (default 60000). |

## Tests

The backend tests need a real Redis on `REDIS_HOST`:

```bash
cd backend && pip install -r requirements-dev.txt && pytest
```

## Deployment

`.github/workflows/ci.yml` runs the backend tests and builds both images on every pull request. On `main`, it pushes `m0ii0m69/clicker-backend` and `m0ii0m69/clicker-frontend` to Docker Hub (`latest` and the commit SHA), and the server pulls them within 5 minutes: merging is deploying. `docker-compose.prod.yml` is the server's compose file.
