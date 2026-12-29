# CLAUDE.md

Ordering, delivery and billing for Amma Mess. FastAPI, Jinja2, PostgreSQL, SQLAlchemy, Alembic. Commands are in `README.md`.

## Layout
- `app/routes/`, `app/main.py`: pages only. `app/rules/`: the only code that changes data. `app/models.py`: tables.
- `app/auth.py`: passwords, sessions, `allow(*roles)`. `app/web.py`: `page()`, `save()`. `app/i18n.py`: (English, Tamil) text.
- `docs/test-cases.md`: test cases and results. `tests/browser_check.py`: a full day in a real browser; never point its full run at the live app.
- `intent.md`: why the project exists. `spec.md`: numbered rules. `mock.html`: draft look, not yet approved. `docs/requirements.md`: the owner's answers. Update `spec.md` when behaviour changes.

## Online version
- Live at https://amma-mess.benisheela.tech, in `/root/amma-mess`. The server also runs ShopAssist AI and other apps, which must keep running. Never reinstall it or change their files, and check `nginx -t` before a reload. `docker-compose.shared.yml` runs the app behind its nginx.
- `docker-compose.online.yml`, `Dockerfile`, `deploy/`. Guide: `docs/go-live.md`. `app/reports.py`: read-only figures.
- On the owner's computer, Docker folder sharing was declined. Rehearse the online version with Docker volumes, not shared folders, and with its own `-p` project name.

## Conventions
- Rules raise `RuleError(code)`; the code is a key in `i18n.py`. Rules do not commit; routes do, through `save()`.
- Every route needs `allow(...)` or `current_staff`, and a test of what it does.
- Use `db.now()` for the time, called through the module, so tests can set the clock.
- Lock the customer before the order (`rules/orders.py`), or two changes can block each other.
- Forms are refilled after a refusal with `old()` and `ticked()` in templates; the router needs `Depends(remember)`.
- Never put phone numbers or private links in a log. `PrivateLog` in `main.py` cleans the access log.
- Money is whole rupees. Balances, dues and paid status are calculated, never stored.
- Ledger rows are never edited or deleted (a trigger enforces it). After any order change, call `ledger.settle()`; it adds the difference.
- Kitchen pages never receive phone numbers or money.
- Every table change needs a migration; `test_models_match_migrations` checks this.
- **[A]** marks an assumption the owner has not confirmed. Ask one question at a time, in plain words.
- The git repository is the parent folder, which has unrelated uncommitted work. Limit git commands to this folder.
