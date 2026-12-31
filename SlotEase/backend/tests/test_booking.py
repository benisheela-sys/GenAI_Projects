from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.config import settings
from app.database import SessionLocal
from app.models import Appointment
from app.slots import candidate_slots, now

TOMORROW = now().date() + timedelta(days=1)


def at(hour, minute=0, day=TOMORROW):
    return datetime.combine(day, time(hour, minute), settings.tz).isoformat()


def book(client, shop, start, **extra):
    return client.post(f"/public/{shop['slug']}/bookings", json={
        "service_id": shop["service_id"], "start_time": start,
        "name": "Karthik S", "phone": "9840012345", **extra})


def slots(client, shop, day=TOMORROW):
    r = client.get(f"/public/{shop['slug']}/slots",
                   params={"service_id": shop["service_id"], "date": day.isoformat()})
    return [s[11:16] for s in r.json()["slots"]]


def test_slots_must_finish_before_closing():
    open_at = datetime(2026, 10, 10, 10, tzinfo=settings.tz)
    found = candidate_slots(open_at, open_at + timedelta(hours=1),
                            timedelta(minutes=45), timedelta(minutes=15))
    assert [f"{s:%H:%M}" for s in found] == ["10:00", "10:15"]


def test_booking_success_and_slot_disappears(client, make_owner):
    shop = make_owner()
    assert "17:30" in slots(client, shop)
    r = book(client, shop, at(17, 30))
    assert r.status_code == 201
    body = r.json()
    assert body["booking_id"].startswith(f"APT-{TOMORROW:%Y%m%d}-")
    assert body["end_time"] == at(18, 15)
    assert body["message"].startswith("Booking confirmed at Glow Salon")
    left = slots(client, shop)
    # 16:45 ends exactly at 17:30, so it stays; everything that overlaps is gone.
    assert "16:45" in left and "18:15" in left
    assert not {"17:00", "17:15", "17:30", "17:45", "18:00"} & set(left)


def test_same_slot_twice_gives_409(client, make_owner):
    shop = make_owner()
    assert book(client, shop, at(17, 30)).status_code == 201
    r = book(client, shop, at(17, 30), phone="9840099999")
    assert r.status_code == 409
    assert r.json() == {"error": "SLOT_TAKEN",
                        "message": "This slot was just booked. Please pick another time."}
    assert book(client, shop, at(17, 45)).status_code == 409  # overlap


def test_twenty_people_at_once_only_one_wins(client, make_owner):
    shop = make_owner()
    with ThreadPoolExecutor(20) as pool:
        codes = list(pool.map(
            lambda i: book(client, shop, at(11), phone=f"98400000{i:02d}").status_code, range(20)))
    assert sorted(codes) == [201] + [409] * 19


def test_database_itself_refuses_duplicates(client, make_owner):
    shop = make_owner()
    book(client, shop, at(11))
    with SessionLocal() as db:
        a = db.scalar(select(Appointment))
        for shift in (0, 15):
            start = a.start_time + timedelta(minutes=shift)
            db.add(Appointment(business_id=a.business_id, service_id=a.service_id,
                               customer_id=a.customer_id, price=1, start_time=start,
                               end_time=start + timedelta(minutes=45)))
            with pytest.raises(IntegrityError):
                db.commit()
            db.rollback()


def test_cancelled_slot_can_be_booked_again(client, make_owner):
    shop = make_owner()
    book(client, shop, at(11))
    url = "/appointments"
    first = client.get(url, params={"date": TOMORROW}, headers=shop["headers"]).json()[0]
    patch = f"{url}/{first['id']}"
    assert client.patch(patch, json={"status": "cancelled"},
                        headers=shop["headers"]).status_code == 200
    assert book(client, shop, at(11)).status_code == 201
    # The cancelled one cannot come back on top of the new one.
    assert client.patch(patch, json={"status": "booked"},
                        headers=shop["headers"]).status_code == 409


@pytest.mark.parametrize("start", [
    at(8), at(18, 30), at(11, 7), at(11, day=TOMORROW - timedelta(days=2)),
    at(11, day=TOMORROW + timedelta(days=200))])
def test_times_not_offered_are_refused(client, make_owner, start):
    assert book(client, make_owner(), start).status_code == 422


def test_bad_phone_is_refused(client, make_owner):
    r = book(client, make_owner(), at(11), phone="12345")
    assert r.status_code == 422 and "10-digit" in r.json()["message"]


def test_closed_day_has_no_slots(client, make_owner):
    shop = make_owner()
    client.put("/working-hours", json=[], headers=shop["headers"])
    assert slots(client, shop) == []
