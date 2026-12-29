"""Dashboard, reports, help and backup warning."""
import os
import re
import secrets
from datetime import date, datetime

import pytest
from conftest import DINNER, LUNCH, TOMORROW_LUNCH

from app import db, reports
from app.rules import delivery, ledger, orders

DAY = date(2027, 1, 5)


@pytest.fixture
def day(s, people, shop, clock):
    """Tuesday: one paid pickup, one unpaid delivery, one charged and one free cancellation, one waiting, one open."""
    by, rider = people["counter"], people["rider"]

    def place(who, qty, handover="pickup", slot=LUNCH, item=None, **extra):
        return orders.place_order(s, by, who.id, slot_key=slot, items={(item or shop.meals).id: qty},
                                  handover=handover, request_key=secrets.token_hex(16), **extra)
    paid, owed = place(shop.near, 2), place(shop.near, 1, "delivery")
    charged, free = place(shop.near, 1), place(shop.near, 5)
    place(shop.new, 3, "delivery")                        # waits for a band: not a sale yet
    place(shop.new, 1, slot=DINNER, item=shop.dosa)       # from the balance, still open
    place(shop.near, 1, slot=TOMORROW_LUNCH)              # another day
    clock(11)
    orders.cancel_order(s, by, charged.id, seen="received", charge="yes")
    orders.cancel_order(s, by, free.id, seen="received", charge="no")
    orders.start_cooking(s, by, LUNCH)
    for o in (paid, owed):
        s.refresh(o)
        orders.advance(s, by, o.id, seen="cooking")
    delivery.assign(s, by, [owed.id], to=f"staff:{rider.id}")
    orders.advance(s, by, paid.id, seen="ready", paid="cash")
    delivery.rider_step(s, owed.id, seen="ready", paid="", rider=rider)
    s.commit()
    return {"paid": paid, "owed": owed, "by": by, "rider": rider}


def test_sales_add_up(s, day):
    r = reports.sales(s, DAY, DAY)
    assert r["meals"] == [(3, 180 + 110 + 90, "Lunch"), (1, 60, "Dinner")]
    assert r["items"] == [("Full meals", 4, 360), ("Dosa", 1, 60)] and r["fees"] == 20 and r["orders"] == 4
    assert sum(x[2] for x in r["items"]) + r["fees"] == sum(x[1] for x in r["meals"]) == 440
    both = reports.sales(s, DAY, date(2027, 1, 6))
    assert both["days"] == [(4, 440, DAY), (1, 90, date(2027, 1, 6))]


def test_money_by_person(s, day, people, shop):
    delivery.rider_step(s, day["owed"].id, seen="picked_up", paid="upi", rider=day["rider"])
    ledger.receive(s, day["by"], shop.new.id, amount="500", method="upi", request_key=secrets.token_hex(16))
    wrong = ledger.receive(s, day["by"], shop.new.id, amount="70", method="cash", request_key=secrets.token_hex(16))
    ledger.reverse(s, people["owner"], wrong.id, note="Typed twice")
    ledger.refund(s, people["owner"], shop.new.id, amount="40", method="cash", note="x",
                  request_key=secrets.token_hex(16))
    rows = {who: (cash, upi) for who, cash, upi in reports.collections(s, DAY, DAY)}
    assert rows == {"Counter": (250, 500), "Rider": (0, 110), "Refunds": (-40, 0), "Corrections": (-70, 0),
                    "Outside riders": (5000, 0)}  # the starting top-up has no staff member in this sample
    assert reports.collections(s, date(2027, 1, 4), date(2027, 1, 4)) == []


def test_two_people_with_one_name_stay_apart(s, day, people, shop):
    people["owner"].name = "Counter"
    ledger.receive(s, people["owner"], shop.new.id, amount="5", method="cash", request_key=secrets.token_hex(16))
    assert [r[0] for r in reports.collections(s, DAY, DAY)].count("Counter") == 2


def test_late_deliveries_follow_the_setting(s, day, clock, as_role):
    clock(13, 0)
    assert reports.late_ids(s) == set()
    clock(13, 1)  # two hours after the 11 AM cut-off
    late = reports.late_ids(s)
    assert day["owed"].id in late and day["paid"].id not in late and len(late) == 2  # the waiting one too
    c = as_role("owner")
    text = c.get("/owner").text
    assert "Late deliveries: 2" in text and "Waiting for a distance band: 1" in text
    assert "LATE" in c.get("/counter").text


def test_dashboard_and_reports_pages(as_role, day):
    c = as_role("owner")
    assert c.get("/").headers["location"] == "/owner"
    text = c.get("/owner").text
    assert "₹440" in text and "₹5180" in text and "Backups are not running" in text
    text = c.get("/owner/reports?first=2027-01-05&last=2027-01-05").text
    assert "₹440" in text and "Full meals" in text and "Sample" not in text  # no customer names
    assert "5 Jan 2027 to 6 Jan 2027" in c.get("/owner/reports?first=2027-01-05&last=2027-01-06").text
    for bad in ("first=2027-01-06&last=2027-01-05", "first=x", "first=2020-01-01&last=2027-01-01", "last=0001-01-01"):
        r = c.get("/owner/reports?" + bad)
        assert r.status_code == 400 and "Choose a first day" in r.text


def test_backup_warning(as_role, monkeypatch, tmp_path):
    monkeypatch.setenv("BACKUP_DIR", str(tmp_path))
    c = as_role("owner")
    assert "There is no backup yet" in c.get("/owner").text
    file = tmp_path / "amma-20270105-023000.dump"
    file.write_text("x")
    assert "Last backup" in c.get("/owner").text and "Backup problem" not in c.get("/owner").text
    old = datetime.now().timestamp() - 27 * 3600
    os.utime(file, (old, old))
    assert "Backup problem" in c.get("/owner").text
    assert db.now().tzinfo


@pytest.mark.parametrize("role, sees", [("owner", {"Counter", "Kitchen", "Rider", "Owner"}), ("counter", {"Counter"}),
                                        ("kitchen", {"Kitchen"}), ("rider", {"Rider"})])
def test_help_shows_only_the_role(as_role, role, sees):
    titles = set(re.findall(r"<h2>(\w+)</h2>", as_role(role).get("/help").text))
    assert titles == sees
