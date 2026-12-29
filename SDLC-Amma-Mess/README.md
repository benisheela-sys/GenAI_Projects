# Amma Mess

Ordering, delivery and billing for Amma Mess. Why it exists is in `intent.md`; what it must do is in `docs/requirements.md`; how it is built is in `docs/design.md`.

**Ready now (steps 1 to 5):** staff logins, menu, delivery fees, settings, customers, order entry, the order list, the kitchen screen, payments, advance balances, dues, monthly statements, the rider page, links for outside riders, cash checks, the owner's dashboard and reports. The WhatsApp bot comes in step 6.

To put it online, so riders can use their phones, follow `docs/go-live.md`. Staff instructions are on the Help page inside the app.

## First time (PowerShell, from this folder)

You need Python and Docker Desktop.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env          # skip if .env exists; then fill in both values
docker compose up -d --wait          # starts the database
.venv\Scripts\python -m alembic upgrade head
.venv\Scripts\python -m app.create_owner
```

## Every time

```powershell
docker compose up -d --wait
.venv\Scripts\python -m alembic upgrade head   # needed after an update; harmless otherwise
.venv\Scripts\python -m uvicorn app.main:app --port 8100
```

Open http://localhost:8100. Press Ctrl+C to stop.

**Never run `docker compose down -v`.** The `-v` deletes the database.

## Tests

```powershell
.venv\Scripts\python -m pytest
```

Tests use a temporary database and do not touch real data. The database must be running.
