# SlotEase

Appointment booking for clinics and salons. FastAPI + PostgreSQL backend, React + Tailwind frontend.

- **This file**: run it on your computer, then put it online.
- **BUILD_GUIDE.md**: how it is built, day by day, if you want to write it yourself.

## Run it on your computer

### Quick way: everything in Docker

With Docker Desktop running, in the `slotease` folder:

```
docker compose up -d --build
docker compose exec api python seed.py
```

Open http://localhost:5173/glow-salon. If port 8000 is already in use, create a file named `.env` next
to `docker-compose.yml` containing `API_PORT=8001` (API docs are then at http://localhost:8001/docs).
Stop with `docker compose down`; your data is kept.

To edit the code with live reload, use the steps below instead (`docker compose stop api web` first).

### Step 1. Install these once

- Python 3.12 or 3.13
- Node.js 22.12 or newer
- Docker Desktop (runs PostgreSQL). No Docker? Create a free database at neon.tech and use its
  connection string in Step 3.

### Step 2. Start the database

Unzip the project, open a terminal in the `slotease` folder, and run:

```
docker compose up -d db
```

### Step 3. Start the backend

Windows (PowerShell):

```
cd backend
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
copy .env.example .env
.venv\Scripts\python seed.py
.venv\Scripts\python -m uvicorn app.main:app --reload
```

Mac or Linux:

```
cd backend
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
cp .env.example .env
.venv/bin/python seed.py
.venv/bin/python -m uvicorn app.main:app --reload
```

Using Neon? Put its connection string in `DATABASE_URL` inside `.env` before running `seed.py`.

Check: http://localhost:8000/docs lists every API endpoint, and you can try them there.

### Step 4. Start the frontend

Open a second terminal in the `slotease` folder:

```
cd frontend
npm install
npm run dev
```

### Step 5. Try it

| Page | Address |
|---|---|
| Customer booking page | http://localhost:5173/glow-salon |
| Owner login | http://localhost:5173/login (demo@example.com / demo12345) |
| New business sign-up | http://localhost:5173/register |

**See double booking blocked:** open the booking page in two windows, choose the same time in both,
then confirm both. The second one gets "This slot was just booked. Please pick another time."

### Step 6. Run the tests

In the `backend` folder: `.venv\Scripts\python -m pytest` (Mac/Linux: `.venv/bin/python -m pytest`).
They create and use a separate database called `slotease_test`. One test sends 20 bookings for the
same slot at the same moment and checks that exactly one succeeds.

## Put it online

Do these in order, because each step needs an address from the one before.

**1. GitHub.** Create an empty repository, then in the `slotease` folder:

```
git init
git add .
git commit -m "SlotEase"
git branch -M main
git remote add origin https://github.com/YOUR-NAME/slotease.git
git push -u origin main
```

`.env` is in `.gitignore`, so your secrets are not uploaded.

**2. Database (Neon).** Create a project and copy the connection string. (Supabase also works: use its
"Session pooler" string.) The tables are created when the backend first starts.

**3. Backend (Render).** New > Web Service > pick the repository. Set Root Directory to `backend` and
Runtime to Docker. Add these environment variables:

| Key | Value |
|---|---|
| `DATABASE_URL` | the connection string from step 2 |
| `JWT_SECRET` | output of `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `FRONTEND_ORIGINS` | `http://localhost:5173` for now |

Check: `https://YOUR-BACKEND.onrender.com/health` shows `{"ok":true}`.

**4. Frontend (Vercel).** Add New > Project > pick the repository. Set Root Directory to `frontend`
and add `VITE_API_URL` = your Render address. Deploy.

**5. Connect them.** In Render, change `FRONTEND_ORIGINS` to your Vercel address, for example
`https://slotease.vercel.app`, with no slash at the end. Save and let it redeploy.

Do not run `seed.py` on the live database: its login is public. Sign up at `/register` instead.

**6. Emails (optional).** Create a Resend API key and set `RESEND_API_KEY` in Render. Until you verify
your own domain in Resend, it only delivers to your own Resend account's email address. After that,
set `EMAIL_FROM` to an address on your domain.

Render's free plan sleeps after 15 minutes without visitors, so the next visitor waits while it wakes.
It also blocks normal SMTP mail ports, which is why Resend is the first choice here. Use a paid
instance once real customers depend on it.

## If something goes wrong

| What you see | Fix |
|---|---|
| "Cannot reach the server" in the browser | The backend is not running, or `VITE_API_URL` / `FRONTEND_ORIGINS` is wrong. They must match the addresses exactly. |
| `connection refused` on port 5432 | Run `docker compose up -d db` and wait a few seconds. |
| Port 5432 already in use | Another PostgreSQL is running. In `docker-compose.yml` use `"127.0.0.1:5433:5432"` and change the port in `.env` too. |
| `jwt_secret` or `database_url` error at start | `.env` is missing from `backend`, or `JWT_SECRET` is shorter than 32 characters. |
| Changed a column in `models.py`, nothing happened | Only missing tables are created, never changed ones. Locally: `docker compose down -v`, start again, reseed. This erases the local data. |
| Changed `VITE_API_URL` on Vercel, no effect | Redeploy. It is read when the site is built. |
