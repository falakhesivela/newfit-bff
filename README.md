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
