# Khatha Back End

FastAPI backend for Khatha.

## Development

```bash
docker compose up --build
```

API: http://localhost:8000  
Docs: http://localhost:8000/docs

Copy `.env.example` to `.env` when running the API outside Docker.

## Database migrations

Migrations run automatically on app startup. Migration scripts live in `migrations/versions/`.

After changing models in `database/models.py`:

```bash
# Generate a new migration
uv run alembic revision --autogenerate -m "describe change"

# Apply migrations
uv run alembic upgrade head

# Roll back one migration
uv run alembic downgrade -1

# Check current revision
uv run alembic current
```

Set `DATABASE_URL` in `.env` (see `.env.example`) when running Alembic locally against the Docker database.

## Seed data

Populate categories, products, and a test admin user (`admin@khatha.local` / `admin12345`):

```bash
make seed
```

With Docker Compose running, this runs inside the `api` container. Otherwise it uses `uv run` locally against `DATABASE_URL`.

To force a local run:

```bash
make seed-local
```

## Railway deploy

The app runs as a Docker container on Railway. The existing `Dockerfile` already listens on `PORT` (Railway sets this automatically).

1. Connect the repo in [Railway](https://railway.com) and deploy from the `Dockerfile`
2. Add all variables from `.env.example` in **Railway → Service → Variables**
3. Set `DATABASE_URL` to your **Neon pooled** connection string (`-pooler` in the host)
4. Set `PUBLIC_FRONTEND_URL` to your Vercel frontend URL
5. Point Paystack/Bob Go webhooks at `{RAILWAY_URL}/webhooks/paystack` and `{RAILWAY_URL}/webhooks/bobgo`

Migrations run automatically on startup. After deploy, check `https://your-service.up.railway.app/health`.

Optional: `railway.toml` configures the `/health` healthcheck.
