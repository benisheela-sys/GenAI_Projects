# Build SlotEase yourself in 5 days

Each day ends with a check. Do not move on until it passes. The finished code is in this project, so
compare yours with the file named in each step.

```
backend/
  app/config.py       settings from .env
  app/database.py     connection, creates tables
  app/models.py       the 6 tables and the double-booking rules
  app/schemas.py      checks incoming data
  app/errors.py       one error format for the whole API
  app/security.py     password hashing, JWT, "which business is this?"
  app/slots.py        free slot calculation
  app/notify.py       email and WhatsApp links
  app/routers/        auth.py, public.py, owner.py
  seed.py             demo data
  tests/
frontend/src/
  api.js  dates.js  ui.jsx
  pages/              Home, Auth, Booking
  dashboard/          Layout, Today, Week, Services, Hours
```

## Day 1: Database

1. Start PostgreSQL (`docker-compose.yml`), create `backend/` with a virtual environment, and install
   `requirements.txt`.
2. Write `config.py` and `database.py`.
3. Write `models.py`: businesses, users, services, working_hours, customers, appointments. Every table
   except `businesses` has a `business_id`.
4. Add the two rules on `appointments`:
   - **Unique** `(business_id, start_time)`: one booking per start time.
   - **Exclusion constraint** on the time range: no overlaps. Unique alone is not enough. A 45-minute
     visit at 10:00 and another at 10:15 have different start times, so unique would accept both.
   - Both skip cancelled rows. Otherwise a cancelled slot could never be booked again.

**Check:** the backend starts and
`docker compose exec db psql -U slotease -c "\d appointments"` shows `uq_appointment_slot` and
`ex_appointment_overlap`.

## Day 2: Login and tenant isolation

1. `security.py`: hash passwords with bcrypt, create a JWT holding the user id, and read it back.
2. `routers/auth.py`: register creates the business, its link name (slug), the owner and default hours.
   Login returns a token.
3. Write `current_business_id`. It gets the business from the **token**, never from the URL or the body.
4. `routers/owner.py`: services and working hours. Every query has
   `.where(X.business_id == business_id)`.
5. When business B asks for a record of business A, answer 404, not 403, so B cannot even learn that it
   exists.

**Check:** `test_tenants_never_see_each_other` passes.

## Day 3: Slots and booking

1. `slots.py`: walk from opening time in 15-minute steps, keep the times where the service ends before
   closing, then remove the past and anything overlapping a booking.
   Two visits overlap when `start < other_end AND end > other_start`.
2. `routers/public.py`: services, slots, bookings.
3. Booking order matters:
   1. Check that the time is one the business offers.
   2. Lock the business row (`with_for_update`), so requests for the same business go one by one.
   3. Insert and commit.
   4. If the database refuses (`IntegrityError`), return 409 `SLOT_TAKEN`.

   Do not write "check if free, then insert" and stop there. Two requests can both see "free" before
   either has saved. The database rule closes that gap.
4. `notify.py`: send email after the response, so a mail failure never cancels a booking.

**Check:** `test_twenty_people_at_once_only_one_wins` passes.

## Day 4: Customer booking page

1. Create the Vite + React app, add Tailwind, and write `api.js`, which turns backend errors into
   JavaScript errors with a `code`.
2. `dates.js`: show every time in `Asia/Kolkata`, whatever the phone's time zone is.
3. `Booking.jsx`: service, day, time, details, confirmation. Design at 390 px wide first.
4. On `SLOT_TAKEN`: show the message, reload the times and **keep the name and phone already typed**.

**Check:** book the same slot from two windows. The second shows the message and a fresh list.

## Day 5: Dashboard and launch

1. `Layout.jsx`: tabs, copy booking link, log out. No token sends you to login.
2. `Today.jsx`: day list with Complete, No-show, Cancel and Undo, plus totals.
3. `Week.jsx`: each block's position is its start time in minutes and its height is its duration.
4. `Services.jsx` and `Hours.jsx`.
5. Deploy with the steps in `README.md`.

**Check:** book from your phone on the live link and see it on the dashboard after a refresh.

## Where this differs from the brief, and why

| Brief | Here | Reason |
|---|---|---|
| Unique `(business_id, start_time)` | Same, ignoring cancelled rows, plus a no-overlap rule | See Day 1 |
| Services can be deleted | They are hidden (`active = false`) | Old appointments keep their service name |
| Price only on services | Also saved on each appointment | A price change does not rewrite past revenue |
| No-show rate from status | no-shows / (completed + no-shows) | Upcoming visits would make the rate look too low |
| `GET /appointments?date=` | Also accepts `days=7` | Used by the weekly calendar |

Extra endpoints: `GET /public/{slug}`, `GET /me`, `GET /working-hours`, `GET /health`.

## Not included yet

Add these before charging real customers, roughly in this order:

1. **Limits on public forms** (login and booking), so nobody can fill a day with fake bookings.
   Phone OTP is the strongest option.
2. **Rs 499 billing**, for example with Razorpay Subscriptions. `businesses.plan` is ready for it.
3. **Forgot password**, using `send_email`.
4. **Alembic migrations**, so you can change tables without losing data.
5. **More than one staff member.** Today each business serves one customer at a time. To change that,
   add a `staff` table and put `staff_id` in both database rules.
6. **Lunch breaks and holidays.**
