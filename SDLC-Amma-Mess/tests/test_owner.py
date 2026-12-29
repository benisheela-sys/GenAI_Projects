from datetime import time
from decimal import Decimal

import pytest
from alembic import command
from alembic.config import Config
from conftest import PASSWORD
from sqlalchemy import select

from app import config
from app.models import FeeBand, Meal, MenuItem, Staff, get_settings

IDLI = {"name_en": "Idli", "name_ta": "இட்லி", "price": "40", "meal": ["1", "4"]}


@pytest.fixture
def owner(as_role):
    return as_role("owner")


def one(s, model):
    s.expire_all()
    return s.scalars(select(model)).one()


def test_models_match_migrations(database):
    command.check(Config(config.ROOT / "alembic.ini"))


def test_meals_start_with_the_owners_cutoffs(s):
    assert [m.cutoff for m in s.scalars(select(Meal).order_by(Meal.id))] == [time(7), time(11), time(15), time(19)]


def test_add_edit_and_finish_an_item(owner, s):
    assert owner.post("/owner/menu", data=IDLI).status_code == 303
    item = one(s, MenuItem)
    assert (item.price, [m.id for m in item.meals], item.available) == (40, [1, 4], True)
    text = owner.get("/owner/menu").text
    assert "இட்லி" in text and "Breakfast, Dinner" in text
    owner.post(f"/owner/menu/{item.id}", data=IDLI | {"price": "45", "meal": ["1"]})
    owner.post(f"/owner/menu/{item.id}/available", data={"available": "0"})
    item = one(s, MenuItem)
    assert (item.price, [m.id for m in item.meals], item.available) == (45, [1], False)
    assert "FINISHED" in owner.get("/owner/menu").text
    owner.post(f"/owner/menu/{item.id}/available", data={"available": "1"})
    assert one(s, MenuItem).available


@pytest.mark.parametrize("bad", [{"price": "0"}, {"price": "-5"}, {"price": "4.5"}, {"price": "10001"}, {"name_ta": " "},
                                 {"meal": []}, {"meal": ["9"]}, {"meal": ["x"]}])
def test_bad_items_are_refused(owner, s, bad):
    assert owner.post("/owner/menu", data=IDLI | bad).status_code == 400
    assert not s.scalars(select(MenuItem)).all()


def test_refused_forms_keep_what_was_typed(owner, people, s):
    text = owner.post("/owner/menu", data=IDLI | {"price": "0", "name_en": "Rava idli"}).text
    assert 'value="Rava idli"' in text and "இட்லி" in text and 'value="1" checked' in text
    owner.post("/owner/menu", data=IDLI)
    item = one(s, MenuItem)
    text = owner.post(f"/owner/menu/{item.id}", data=IDLI | {"name_en": "Mini idli", "price": "0"}).text
    assert 'value="Mini idli"' in text and "<details open>" in text
    assert 'value="Far"' in owner.post("/owner/fees", data={"label": "Far", "up_to_km": "9", "fee": "5"}).text
    text = owner.post("/owner/staff", data={"name": "Ravi", "login": "ravi", "password": "secret", "role": "rider"}).text
    assert 'value="Ravi"' in text and 'value="ravi"' in text and '"rider" selected' in text and "secret" not in text
    text = owner.post(f"/owner/staff/{people['kitchen'].id}", data={"name": "", "role": "counter", "active": "1"}).text
    assert '"counter" selected' in text
    assert 'value="bad id"' in owner.post("/owner/settings", data={"upi_id": "bad id", "low_balance": "1"}).text


def test_names_are_escaped(owner):
    owner.post("/owner/menu", data=IDLI | {"name_en": "<script>x"})
    assert "<script>" not in owner.get("/owner/menu").text


def test_missing_entries(owner):
    assert owner.post("/owner/menu/99999", data=IDLI).status_code == 400
    assert owner.post("/owner/menu/99999999999/available").status_code == 400
    assert owner.post("/owner/fees/99999/remove").status_code == 400


def test_fee_bands(owner, s):
    near = {"label": "Near", "up_to_km": "2", "fee": "0"}
    assert owner.post("/owner/fees", data=near).status_code == 303
    assert owner.post("/owner/fees", data=near | {"up_to_km": "2.0"}).status_code == 400  # same distance
    for bad in ({"up_to_km": "5.1"}, {"up_to_km": "0"}, {"up_to_km": "nan"}, {"fee": "-1"}, {"label": ""}):
        assert owner.post("/owner/fees", data=near | bad).status_code == 400
    band = one(s, FeeBand)
    assert owner.post(f"/owner/fees/{band.id}", data=near | {"up_to_km": "2.5", "fee": "15"}).status_code == 303
    band = one(s, FeeBand)
    assert (band.up_to_km, band.fee) == (Decimal("2.5"), 15)
    assert "up to 2.5 km" in owner.get("/owner/fees").text
    owner.post(f"/owner/fees/{band.id}/remove")
    s.expire_all()
    assert not s.scalars(select(FeeBand)).all()


def test_cutoff_and_meal_switch(owner, s):
    assert owner.post("/owner/meals/2", data={"cutoff": "10:30"}).status_code == 303
    s.expire_all()
    assert (s.get(Meal, 2).cutoff, s.get(Meal, 2).active) == (time(10, 30), False)
    assert owner.post("/owner/meals/2", data={"cutoff": "25:00", "active": "1"}).status_code == 400
    assert "not served" in owner.get("/owner/settings").text


def test_payment_settings(owner, s):
    good = {"upi_id": "ammamess@okbank", "upi_name": "Amma Mess", "low_balance": "300", "late_minutes": "90"}
    assert owner.post("/owner/settings", data=good).status_code == 303
    assert get_settings(s) == good
    assert owner.post("/owner/settings", data=good | {"upi_id": "no-at-sign"}).status_code == 400
    assert owner.post("/owner/settings", data=good | {"low_balance": "x"}).status_code == 400
    assert owner.post("/owner/settings", data=good | {"late_minutes": "5"}).status_code == 400
    assert "ammamess@okbank" in owner.get("/owner/settings").text


def test_add_staff_who_can_then_sign_in(owner):
    new = {"name": "Ravi", "login": "Ravi.K", "password": "ravi-pass-1", "role": "rider"}
    assert owner.post("/owner/staff", data=new).status_code == 303
    assert "already used" in owner.post("/owner/staff", data=new).text
    for bad in ({"login": "a b"}, {"password": "short"}, {"role": "boss"}, {"name": ""}):
        assert owner.post("/owner/staff", data=new | {"login": "other"} | bad).status_code == 400
    assert owner.post("/login", data={"login": "ravi.k", "password": "ravi-pass-1"}).status_code == 303


def test_switching_off_staff_signs_them_out(as_role, people):
    cookie = as_role("counter").cookies["staff"]
    c = as_role("owner")
    c.post(f"/owner/staff/{people['counter'].id}", data={"name": "Counter", "role": "counter"})
    c.cookies.clear()
    assert c.get("/", headers={"cookie": f"staff={cookie}"}).status_code == 303
    assert c.post("/login", data={"login": "counter", "password": PASSWORD}).status_code == 403


def test_owner_can_reset_a_password(owner, people):
    r = owner.post(f"/owner/staff/{people['kitchen'].id}",
                   data={"name": "Kitchen", "role": "kitchen", "active": "1", "password": "new-password"})
    assert r.status_code == 303
    assert owner.post("/login", data={"login": "kitchen", "password": PASSWORD}).status_code == 403
    assert owner.post("/login", data={"login": "kitchen", "password": "new-password"}).status_code == 303


def test_owner_cannot_lock_themselves_out(owner, people, s):
    mine = f"/owner/staff/{people['owner'].id}"
    assert owner.post(mine, data={"name": "Owner", "role": "owner"}).status_code == 400
    assert owner.post(mine, data={"name": "Owner", "role": "counter", "active": "1"}).status_code == 400
    r = owner.post(mine, data={"name": "Amma", "role": "owner", "active": "1", "password": "new-password"})
    assert r.status_code == 303 and "Orders today" in owner.get("/owner").text
    s.expire_all()
    assert s.get(Staff, people["owner"].id).active
