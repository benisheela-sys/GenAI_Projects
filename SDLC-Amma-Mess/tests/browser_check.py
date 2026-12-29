"""One full day at the mess, in a real browser at phone size. See docs/test-cases.md.

    python tests/browser_check.py              uses its own temporary database and server
    python tests/browser_check.py --live URL   checks an online copy without signing in or saving anything
"""
import collections
import os
import random
import re
import secrets
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright  # noqa: E402
from sqlalchemy import create_engine, make_url, text  # noqa: E402

PORT, PW = 8137, "sample-pass-1"
U = f"http://localhost:{PORT}"
OUT = Path(tempfile.mkdtemp(prefix="amma-browser-"))
RESULTS, SCREENS = [], {}
AUDIT = """()=>{const bad=[],rgb=c=>c.match(/[\\d.]+/g).map(Number),
L=c=>{const a=c.slice(0,3).map(v=>{v/=255;return v<=.03928?v/12.92:((v+.055)/1.055)**2.4});return .2126*a[0]+.7152*a[1]+.0722*a[2]},
bg=e=>{for(;e;e=e.parentElement){const c=rgb(getComputedStyle(e).backgroundColor);if(c.length<4||c[3]>0)return c}return[255,255,255]};
if(document.documentElement.scrollWidth>innerWidth)bad.push("scrolls sideways");
for(const e of document.querySelectorAll("nav a,button,input,select,label.choice"))
 if(e.offsetParent&&e.type!="hidden"&&!["checkbox","radio"].includes(e.type)&&e.getBoundingClientRect().height<47.9)bad.push("small: "+(e.textContent||e.name).trim().slice(0,30));
for(const e of document.querySelectorAll("a.card.link>b")){const q=document.createRange();q.selectNodeContents(e);
 if(!e.querySelector("br")&&q.getClientRects().length>1)bad.push("broken word: "+e.textContent.trim())}
for(const e of document.querySelectorAll("body *"))if(e.offsetParent&&[...e.childNodes].some(n=>n.nodeType==3&&n.textContent.trim())){
 const a=L(rgb(getComputedStyle(e).color)),b=L(bg(e)),r=(Math.max(a,b)+.05)/(Math.min(a,b)+.05);if(r<4.5)bad.push("contrast "+r.toFixed(1)+": "+e.textContent.trim().slice(0,30))}
return [...new Set(bad)]}"""


def case(number, title):
    def run(check):
        try:
            note, ok = check() or "", True
        except Exception as e:
            note, ok = (str(e) or traceback.format_exc()).strip().splitlines()[0][:220], False
            if not isinstance(e, AssertionError):
                note += f" (line {traceback.extract_tb(e.__traceback__)[1].lineno})"
        RESULTS.append(ok)
        print(f"{'PASS' if ok else 'FAIL'} | {number} | {title} | {note}", flush=True)
    return run


def same(got, want, what=""):
    assert got == want, f"{what}: expected {want!r}, got {got!r}"


def live(url):
    from app.main import app
    with sync_playwright() as p:
        b = browser(p)
        g = b.new_context(viewport={"width": 360, "height": 640}).new_page()

        @case("L1", "The sign-in page opens over https")
        def _():
            r = g.goto(url + "/login")
            same(r.status, 200, "page")
            assert g.locator("h1").inner_text() == "Staff sign in" and g.url.startswith("https://")
            same(g.evaluate(AUDIT), [], "screen")

        @case("L2", "http moves to https")
        def _():
            assert g.goto(url.replace("https", "http") + "/login").url.startswith("https://")

        @case("L3", "No page opens without signing in")
        def _():
            from fastapi.routing import APIRoute
            found = []

            def walk(routes, prefix=""):
                for r in routes:
                    if isinstance(r, APIRoute):
                        found.append((prefix + r.path, "GET" in r.methods))
                    elif getattr(r, "original_router", None) is not None:
                        walk(r.original_router.routes, prefix + getattr(r.include_context, "prefix", ""))
            walk(app.routes)
            tried = 0
            for path, get in found:
                if path in ("/login", "/logout") or path.startswith("/r/") or not get:
                    continue
                r = g.request.get(url + re.sub(r"\{.*?\}", "1", path), max_redirects=0)
                assert r.status == 303 and r.headers["location"].endswith("/login"), f"{path} gave {r.status}"
                tried += 1
            assert tried > 20, f"only {tried} pages found"
            return f"{tried} pages tried"

        @case("L4", "A wrong private link and the programmer pages show nothing")
        def _():
            for path in ("/r/" + "x" * 43, "/docs", "/openapi.json", "/.env", "/static/../.env"):
                same(g.request.get(url + path).status, 404, path)

        @case("L5", "Privacy settings are sent with each page")
        def _():
            h = g.request.get(url + "/login").headers
            assert h["cache-control"] == "no-store" and "noindex" in h["x-robots-tag"] and h["x-frame-options"] == "DENY"
            assert "strict-transport-security" in h
        b.close()


def browser(p):
    try:
        return p.chromium.launch(channel="chrome")
    except Exception:
        return p.chromium.launch(channel="msedge")


def day(p, sql, new_session):
    b = browser(p)
    phone = {"viewport": {"width": 360, "height": 640}}
    errors, made = [], {}

    def fresh():
        g = b.new_context(**phone).new_page()
        g.set_default_timeout(6000)
        g.on("pageerror", lambda e: errors.append(str(e)))
        return g

    def sign_in(login, password=PW):
        g = fresh()
        g.goto(U)
        g.fill("[name=login]", login)
        g.fill("[name=password]", password)
        g.click("main button")
        return g

    def look(g, name):
        SCREENS[name] = g.evaluate(AUDIT)
        g.screenshot(path=OUT / f"{name}.png", full_page=True)

    def send(g, action):
        g.locator(f'form[action="{action}"] button.main').first.click()

    def start_order(g, phone_number, meal="Lunch"):
        g.goto(U + "/counter/new")
        g.fill("[name=phone]", phone_number)
        g.locator("label.choice", has_text=f", {meal}").first.click()
        g.click("text=Next")
        g.wait_for_selector("text=Save order")

    def fill_order(g, items, handover, pay=None, new=None):
        for item, qty in items.items():
            g.locator("label.item", has_text=item).locator("input").fill(str(qty))
        g.check(f"[name=handover][value={handover}]")
        if pay:
            g.check(f"[name=pay][value={pay}]")
        if new:
            g.fill("[name=name]", new["name"])
            g.check(f"[name=pay_type][value={new['pay']}]")
            g.fill("[name=address]", new.get("address", ""))
            if new.get("band"):
                g.select_option("[name=band]", index=new["band"])

    def order(g, number, phone_number, *a, **k):
        start_order(g, phone_number)
        fill_order(g, *a, **k)
        g.click("text=Save order")
        g.wait_for_url("**/counter/orders/*")
        same(g.locator("h1").inner_text(), f"Order {number}", "number")
        made[number] = g.url.split("?")[0]

    def total(g):
        return g.locator(".row.total span").last.inner_text()

    def tag(g, number):
        g.goto(made[number])
        return g.locator(".tag").first.inner_text()

    def customer(g, number):
        g.goto(U + f"/counter/customers?q={number}")
        g.locator("a.card.link").first.click()
        g.wait_for_selector("text=Save customer")

    def balance(g, number):
        customer(g, number)
        return g.locator(".card .row").first.inner_text().replace("\n", " ")

    def cutoff(g, meal, at):
        g.goto(U + "/owner/settings")
        f = g.locator("form.card", has_text=meal).first
        f.locator("[name=cutoff]").fill(at)
        f.locator("button").click()
        g.wait_for_selector("[role=status]")

    A, B, C, D, E_ = (f"900000020{n}" for n in range(1, 6))
    me = {}

    @case("S1", "Wrong password is refused; the right one opens Today")
    def _():
        g = sign_in("amma", "wrong-pass-1")
        assert g.locator("[role=alert]").is_visible() and g.input_value("[name=login]") == "amma"
        g.fill("[name=password]", PW)
        g.click("main button")
        g.wait_for_selector("h1:has-text('Today')")
        look(g, "today-empty")
        me["owner"] = g

    @case("S2", "Owner adds the menu in English and Tamil")
    def _():
        g = me["owner"]
        for en, ta, price in (("Full meals", "முழு சாப்பாடு", 90), ("Curd rice", "தயிர் சாதம்", 50), ("Lemon rice", "எலுமிச்சை சாதம்", 50)):
            g.goto(U + "/owner/menu")
            f = g.locator('form[action="/owner/menu"]')
            f.locator("[name=name_en]").fill(en)
            f.locator("[name=name_ta]").fill(ta)
            f.locator("[name=price]").fill(str(price))
            for meal in ("Lunch", "Dinner"):
                f.locator("label.choice", has_text=meal).click()
            send(g, "/owner/menu")
            g.wait_for_selector("[role=status]")
        g.locator(".card", has_text="Lemon rice").locator("text=Mark finished").click()
        g.wait_for_selector("text=FINISHED")
        look(g, "menu")

    @case("S3", "Owner sets delivery fees by distance")
    def _():
        g = me["owner"]
        for label, km, fee in (("Near", 2, 20), ("Far", 5, 40)):
            g.goto(U + "/owner/fees")
            f = g.locator('form[action="/owner/fees"]')
            for k, v in (("label", label), ("up_to_km", km), ("fee", fee)):
                f.locator(f"[name={k}]").fill(str(v))
            send(g, "/owner/fees")
            g.wait_for_selector("[role=status]")
        same(g.locator(".card").count(), 2, "bands")
        look(g, "fees")

    @case("S4", "Owner adds staff; a short password is refused")
    def _():
        g = me["owner"]
        for name, login, role in (("Counter Sample", "front", "counter"), ("Kitchen Sample", "cook", "kitchen"), ("Ravi Sample", "ravi", "rider"), ("Leaver Sample", "leaver", "counter")):
            g.goto(U + "/owner/staff")
            f = g.locator('form[action="/owner/staff"]')
            f.locator("[name=name]").fill(name)
            f.locator("[name=login]").fill(login)
            f.locator("[name=role]").select_option(role)
            if login == "front":
                g.evaluate("document.querySelector('form[action=\"/owner/staff\"]').noValidate=true")
                f.locator("[name=password]").fill("short")
                send(g, "/owner/staff")
                assert "at least 8" in g.locator("[role=alert]").inner_text()
                same(g.locator('form[action="/owner/staff"] [name=name]').input_value(), name, "name kept")
                f = g.locator('form[action="/owner/staff"]')
            f.locator("[name=password]").fill(PW)
            send(g, "/owner/staff")
            g.wait_for_selector("[role=status]")
        look(g, "staff")
        for key, login in (("counter", "front"), ("kitchen", "cook"), ("rider", "ravi"), ("leaver", "leaver")):
            me[key] = sign_in(login)
            me[key].wait_for_selector("text=Sign out")

    @case("S5", "Each person can open only their own pages")
    def _():
        for who, closed in (("counter", ("/owner", "/owner/reports", "/owner/staff", "/kitchen", "/rider")), ("kitchen", ("/counter", "/counter/customers", "/owner", "/rider")), ("rider", ("/counter", "/kitchen", "/owner", "/counter/money"))):
            for path in closed:
                same(me[who].request.get(U + path).status, 403, f"{who} {path}")

    cutoff(me["owner"], "Lunch", "23:59")
    cutoff(me["owner"], "Dinner", "23:59")
    c = me["counter"]

    @case("O1", "New customer, pickup order")
    def _():
        start_order(c, A)
        assert not c.locator("label.item", has_text="Lemon rice").count(), "a finished item is offered"
        look(c, "new-order")
        fill_order(c, {"Full meals": 1, "Curd rice": 1}, "pickup", new={"name": "Asha Sample", "pay": "handover"})
        c.click("text=Save order")
        c.wait_for_url("**/counter/orders/*")
        same((c.locator("h1").inner_text(), total(c)), ("Order 101", "₹140"), "order")
        made[101] = c.url.split("?")[0]
        look(c, "order")

    @case("O2", "New delivery customer waits for a distance band, then the fee is added")
    def _():
        order(c, 102, B, {"Full meals": 2}, "delivery", new={"name": "Bala Sample", "pay": "handover", "address": "2 Test Street"})
        assert "waits until" in c.inner_text("main") and "not set" in c.inner_text("main")
        c.click("text=Set the distance band")
        c.select_option("[name=band]", index=1)
        c.click("text=Save customer")
        c.wait_for_selector("[role=status]")
        c.goto(made[102])
        same(total(c), "₹200", "total with ₹20 fee")

    @case("O3", "Advance customer: top-up, then the order comes out of the balance")
    def _():
        c.goto(U + "/counter/customers/new")
        c.fill("[name=phone]", C)
        c.fill("[name=name]", "Chitra Sample")
        c.check("[name=pay_type][value=advance]")
        c.fill("[name=address]", "3 Test Street")
        c.select_option("[name=band]", index=1)
        c.click("text=Save customer")
        c.wait_for_selector("[role=status]")
        customer(c, C)
        c.click("summary:has-text('Record a top-up')")
        c.fill("[name=amount]", "500")
        c.check("[name=method][value=upi]")
        c.click("text=Save money received")
        c.wait_for_selector("[role=status]")
        same(balance(c, C), "Balance ₹500", "after the top-up")
        order(c, 103, C, {"Full meals": 2}, "delivery", pay="advance")
        same(balance(c, C), "Balance ₹300", "after the order")

    @case("O4", "Balance too low: refused, what was typed stays, then paid at handover")
    def _():
        start_order(c, C)
        fill_order(c, {"Full meals": 4}, "pickup", pay="advance")
        c.click("text=Save order")
        c.wait_for_selector("[role=alert]")
        note = c.locator("[role=alert]").inner_text()
        same(c.locator("label.item", has_text="Full meals").locator("input").input_value(), "4", "quantity kept")
        look(c, "refused")
        c.check("[name=pay][value=handover]")
        c.click("text=Save order")
        c.wait_for_url("**/counter/orders/*")
        same((c.locator("h1").inner_text(), total(c)), ("Order 104", "₹360"), "order")
        made[104] = c.url.split("?")[0]
        same(balance(c, C), "Balance ₹300", "balance not touched")
        return f"Message: {note}"

    @case("O5", "Double tap on Save order makes one order")
    def _():
        start_order(c, A)
        fill_order(c, {"Curd rice": 1}, "pickup")
        c.dblclick("text=Save order")
        c.wait_for_url("**/counter/orders/*")
        same(sql("select count(*) from orders"), 5, "orders")
        same(c.locator(".tag").first.inner_text(), "Received", "status")
        made[105] = c.url.split("?")[0]

    @case("O6", "Change an order before cooking")
    def _():
        c.goto(made[101] + "/change")
        c.locator("label.item", has_text="Full meals").locator("input").fill("2")
        look(c, "change")
        c.click("text=Save changes")
        c.wait_for_url("**/orders/*saved*")
        same(total(c), "₹230", "total")

    @case("O7", "Cancel before the cut-off returns the advance")
    def _():
        order(c, 106, C, {"Curd rice": 2}, "pickup", pay="advance")
        same(balance(c, C), "Balance ₹200", "after the order")
        c.goto(made[106])
        c.click("summary:has-text('Cancel this order')")
        c.click("button.danger")
        c.wait_for_selector("text=The customer was not charged.")
        same(balance(c, C), "Balance ₹300", "after cancelling")

    @case("O8", "A new price does not change old orders")
    def _():
        g = me["owner"]
        for price in ("100", "90"):
            g.goto(U + "/owner/menu")
            card = g.locator(".card", has_text="Full meals")
            card.locator("summary").click()
            card.locator("[name=price]").fill(price)
            card.locator("button.main").click()
            g.wait_for_selector("[role=status]")
            if price == "100":
                start_order(c, A)
                assert "₹100" in c.locator("label.item", has_text="Full meals").inner_text()
                c.goto(made[101])
                same(total(c), "₹230", "old order")

    @case("O9", "Find: a wrong number and an empty search explain what to do")
    def _():
        for typed, words in (("999", "There is no order 999 today"), ("", "number"), ("abc", "Order not found")):
            c.goto(U + "/counter")
            c.fill("[name=number]", typed)
            c.click("text=Find")
            assert words in c.locator("[role=alert]").inner_text(), f"search {typed!r}"
        c.fill("[name=number]", "101")
        c.click("text=Find")
        same(c.locator("h1").inner_text(), "Order 101", "right number")

    order(c, 107, D, {"Full meals": 1}, "delivery", new={"name": "Devi Sample", "pay": "handover", "address": "4 Test Street", "band": 2})
    order(c, 108, E_, {"Full meals": 5}, "delivery", new={"name": "Elan Sample", "pay": "handover", "address": "5 Test Street"})
    order(c, 109, B, {"Curd rice": 1}, "delivery")
    k = me["kitchen"]
    lunch = lambda: k.goto(U + k.locator("nav.chips a", has_text="Lunch").first.get_attribute("href"))  # noqa: E731

    def kitchen_totals():
        t = k.locator("h2:has-text('Total for this meal') + table tr")
        return {r.locator(".food").inner_text().split("\n")[0]: int(r.locator(".qty").inner_text()) for r in t.all()}

    @case("K1", "Kitchen totals are right, and cooking cannot start early")
    def _():
        k.goto(U + "/kitchen")
        lunch()
        same(kitchen_totals(), {"Full meals": 11, "Curd rice": 3}, "totals")
        assert "1 more waiting" in k.inner_text("main") and not k.locator("text=Start cooking").count()

    @case("K2", "Kitchen never receives names, phone numbers, addresses or money")
    def _():
        html = k.content()
        for word in ("Sample", "90000002", "Test Street", "₹"):
            assert word not in html.replace("Kitchen Sample", ""), f"found {word}"

    cutoff(me["owner"], "Lunch", "00:01")

    @case("K3", "After the cut-off, one button starts the meal; the waiting order stays")
    def _():
        lunch()
        look(k, "kitchen")
        assert "Moves 7 new orders" in k.inner_text("main")
        k.click("text=Start cooking all lunch orders")
        k.wait_for_selector("text=To pack: 7")
        same((tag(c, 101), tag(c, 108)), ("Cooking", "Received"), "status")

    @case("K4", "A late order needs a reason, and the kitchen sees only the new one")
    def _():
        start_order(c, A)
        fill_order(c, {"Curd rice": 1}, "pickup")
        c.evaluate("document.querySelector('main form').noValidate=true")
        c.click("text=Save order")
        c.wait_for_selector("[role=alert]")
        c.fill("[name=late_reason]", "Called late")
        c.click("text=Save order")
        c.wait_for_url("**/counter/orders/*")
        made[110] = c.url.split("?")[0]
        lunch()
        assert "New orders to add" in k.inner_text("main") and "Moves 1 new order " in k.inner_text("main")
        k.click("text=Start cooking all lunch orders")
        k.wait_for_selector("text=To pack: 8")

    @case("K5", "An out-of-date screen or a double tap does not skip a step")
    def _():
        c.goto(made[101])
        other = c.context.new_page()
        other.goto(made[101])
        c.click("text=Mark ready")
        c.wait_for_selector("text=Mark picked up")
        other.click("text=Mark ready")
        other.wait_for_load_state()
        same(tag(other, 101), "Ready", "status")
        other.close()
        lunch()
        card = k.locator(".card.order", has=k.locator(".number", has_text="102"))
        card.locator("button").dblclick()
        k.wait_for_selector("text=To pack: 6")
        same(sql("select count(*) from orders where status='ready'"), 2, "ready orders after the double tap")

    @case("K6", "Kitchen marks every order ready")
    def _():
        look(k, "packing")
        lunch()
        for left in range(5, -1, -1):
            k.locator("text=Mark ready").first.click()
            k.wait_for_selector(f"text=To pack: {left}" if left else "text=Ready or handed over: 8")

    def collect(number, how):
        c.goto(made[number])
        c.check(f"[name=paid][value={how}]")
        c.locator("main form button.main").click()
        c.wait_for_selector("text=Finished.")

    @case("H1", "Pickup: cash, UPI, and not paid")
    def _():
        c.goto(made[101])
        c.click("text=Mark picked up")  # nothing chosen: the browser stops it
        same(c.locator(".tag").first.inner_text(), "Ready", "without choosing")
        collect(101, "cash")
        collect(104, "upi")
        collect(105, "none")
        collect(110, "cash")
        c.goto(U + "/counter/money")
        assert "Asha Sample" in c.inner_text("main") and "₹50" in c.inner_text("main")
        look(c, "money")

    @case("H2", "A due is paid later; paying too much is refused")
    def _():
        same(balance(c, A), "Owes ₹50", "due")
        for amount, ok in (("80", False), ("50", True)):
            if not c.locator("[name=amount]").is_visible():
                c.click("summary:has-text('Record a payment')")
            c.fill("[name=amount]", amount)
            c.check("[name=method][value=cash]")
            c.click("text=Save money received")
            c.wait_for_selector("[role=status]" if ok else "[role=alert]")
        same(balance(c, A), "Balance ₹0", "after paying")

    @case("D1", "A delivery cannot leave without a rider")
    def _():
        c.goto(made[102])
        assert c.locator("text=Choose a rider").count() and not c.locator("text=Rider picked up").count()

    def give(numbers, to, name=""):
        c.goto(U + "/counter/deliveries")
        for n in numbers:
            c.locator("label.choice.card", has_text=str(n)).click()
        c.locator("label.choice", has_text=to).click()
        if name:
            c.fill("[name=outside_name]", name)
        c.click("text=Give to rider")
        c.wait_for_selector("[role=status]")

    r = me["rider"]

    @case("D2", "Rider sees only the orders given to them")
    def _():
        give((102, 103, 109), "Ravi Sample")
        give((107,), "A new outside rider", "Temp Sample")
        me["link"] = c.input_value("input[readonly]")
        look(c, "deliveries")
        r.goto(U + "/rider")
        same(sorted(r.locator(".card .number").all_inner_texts()), ["102", "103", "109"], "list")
        assert "Devi" not in r.content()
        look(r, "rider")

    @case("D3", "A cancelled order is announced to the rider")
    def _():
        c.goto(made[109])
        c.click("summary:has-text('Cancel this order')")
        c.check("[name=charge][value=no]")
        c.click("button.danger")
        c.wait_for_selector("text=Cancelled.")
        r.goto(U + "/rider")
        assert "Order 109 was cancelled" in r.inner_text("main")

    @case("D4", "Rider delivers: cash from one, nothing from the advance customer")
    def _():
        for _ in range(2):
            r.locator("button:has-text('Picked up')").first.click()
            r.wait_for_load_state()
        look(r, "rider-out")
        assert "Collect ₹200" in r.inner_text("main") and "Nothing to collect" in r.inner_text("main")
        r.locator("[name=paid][value=cash]").first.check()
        r.locator(".card", has_text="Bala Sample").locator("button:has-text('Delivered')").click()
        r.wait_for_load_state()
        r.locator(".card", has_text="Chitra Sample").locator("button:has-text('Delivered')").click()
        r.wait_for_selector("text=You have no deliveries now")
        assert "Cash to hand over: ₹200" in r.inner_text("main")

    @case("D5", "Outside rider's link works without a login, and stops when the counter stops it")
    def _():
        x = fresh()
        x.goto(me["link"])
        same(x.locator(".card .number").all_inner_texts(), ["107"], "list")
        x.click("button:has-text('Picked up')")
        x.wait_for_selector("text=Delivered")
        look(x, "outside-rider")
        c.goto(U + "/counter/deliveries")
        c.click("summary:has-text('Stop this link')")
        c.click("text=Stop the link")
        c.wait_for_load_state()
        r404 = x.goto(me["link"])
        same(r404.status, 404, "stopped link")
        assert "Devi" not in x.content()
        look(x, "link-stopped")
        collect(107, "upi")  # the counter finishes it

    @case("D6", "Cash check: a wrong count needs a reason")
    def _():
        c.goto(U + "/counter/cash")
        same(c.locator(".card .number").first.inner_text(), "₹200", "expected")
        c.fill("[name=counted]", "150")
        c.click("text=Save cash from")
        c.wait_for_selector("[role=alert]")
        same(c.input_value("[name=counted]"), "150", "count kept")
        c.fill("[name=note]", "Gave change")
        c.click("text=Save cash from")
        c.wait_for_selector("text=₹50 missing")
        look(c, "cash")

    o = me["owner"]

    @case("M1", "Only the owner can refund or undo; the balance follows")
    def _():
        customer(c, C)
        assert not c.locator("summary:has-text('Refund')").count() and not c.locator("summary:has-text('Undo')").count()
        customer(o, C)
        o.click("summary:has-text('Refund')")
        f = o.locator("form[action$=refund]")
        f.locator("[name=amount]").fill("100")
        f.locator("[value=cash]").check()
        f.locator("[name=note]").fill("Asked for it")
        f.locator("button").click()
        o.wait_for_selector("[role=status]")
        same(balance(o, C), "Balance ₹200", "after the refund")
        o.click("summary:has-text('Record a top-up')")
        f = o.locator("form[action$=receive]")
        f.locator("[name=amount]").fill("70")
        f.locator("[value=cash]").check()
        f.locator("button").click()
        o.wait_for_selector("[role=status]")
        same(balance(o, C), "Balance ₹270", "after a wrong top-up")
        o.click("summary:has-text('Latest money entries')")
        o.locator("summary:has-text('Undo this entry')").first.click()
        o.locator("form[action$=undo] [name=note]").first.fill("Wrong person")
        o.locator("form[action$=undo] button").first.click()
        o.wait_for_selector("[role=status]")
        same(balance(o, C), "Balance ₹200", "after undoing it")
        look(o, "customer")

    @case("M2", "The monthly statement ends with the same balance")
    def _():
        o.click("text=Monthly statement")
        o.wait_for_selector("table.lines")
        same(o.locator(".big").inner_text(), "Balance: ₹200", "closing")
        look(o, "statement")

    @case("R1", "Today's figures match totals worked out by hand")
    def _():
        o.goto(U + "/owner")
        rows = dict(x.inner_text().split("\n")[:2] for x in o.locator(".card .row").all())
        same(rows, {"Orders today": "7", "Sales today": "₹1220", "Cash received": "₹430", "UPI received": "₹990"}, "figures")
        assert "Waiting for a distance band: 1" in o.inner_text("main")
        look(o, "today")
        return "7 orders, sales ₹1220, cash ₹430, UPI ₹990"

    @case("R2", "Reports match by item, meal and person, with no customer names")
    def _():
        o.goto(U + "/owner/reports")
        body = o.inner_text("main")
        cells = [re.split(r"\s*\t\s*", x) for x in body.split("\n")]
        for want in (["Full meals", "11", "₹990"], ["Curd rice", "3", "₹150"], ["Delivery fees", "", "₹80"], ["Lunch", "7", "₹1220"], ["Total", "₹430", "₹990"], ["Ravi Sample", "₹200", "₹0"]):
            assert want in cells or [x for x in want if x] in [[y for y in z if y] for z in cells], f"missing {want}"
        for name in ("Asha", "Bala", "Chitra", "Devi", "Elan"):
            assert name not in body
        look(o, "reports")

    @case("A1", "Switching off a staff member signs them out at once")
    def _():
        o.goto(U + "/owner/staff")
        card = o.locator(".card", has_text="Leaver Sample")
        card.locator("summary").click()
        card.locator("[name=active]").uncheck()
        card.locator("button.main").click()
        o.wait_for_selector("[role=status]")
        g = me["leaver"]
        g.goto(U + "/counter")
        assert g.url.endswith("/login")

    @case("A2", "After sign out, Back does not show private pages")
    def _():
        g = sign_in("front")
        g.goto(U + "/counter/customers")
        g.click("text=Sign out")
        g.wait_for_url("**/login")
        g.go_back()
        assert "Asha" not in g.content()

    @case("A3", "Five wrong passwords lock that login for five minutes")
    def _():
        g = fresh()
        for n in range(6):
            r_ = g.request.post(U + "/login", form={"login": "cook", "password": "nope-nope"}, max_redirects=0)
        same(r_.status, 429, "sixth try")
        same(g.request.post(U + "/login", form={"login": "cook", "password": PW}, max_redirects=0).status, 429, "right password while locked")

    @case("V1", "300 orders for one meal: totals match and pages stay quick")
    def _():
        want = new_session()
        k.goto(U + "/kitchen")
        k.goto(U + k.locator("nav.chips a", has_text="Dinner").first.get_attribute("href"))
        same(kitchen_totals(), want, "kitchen totals")
        times = []
        for g, path in ((c, "/counter"), (o, "/owner"), (o, "/owner/reports"), (k, "/kitchen")):
            t = time.perf_counter()
            g.goto(U + path)
            times.append(time.perf_counter() - t)
        look(c, "list-300")
        assert max(times) < 2, f"slowest page took {max(times):.1f} s"
        return f"totals {want}, slowest page {max(times):.2f} s"

    @case("X1", "Every screen fits a small phone, with large buttons and clear text")
    def _():
        for who, path, name in ((o, "/owner/settings", "settings"), (c, "/counter/new", "find-customer"), (c, "/counter/customers", "customers"), (c, "/help", "help"), (c, "/password", "password")):
            who.goto(U + path)
            look(who, name)
        bad = {n: v for n, v in SCREENS.items() if v}
        assert not bad, str(bad)
        return f"{len(SCREENS)} screens"

    @case("X2", "No page had a script error")
    def _():
        same(errors, [], "errors")
    b.close()


def main():
    from app import config
    real = make_url(config.database_url())
    test = real.set(database=f"amma_browser_{os.getpid()}")
    admin = create_engine(real, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f'CREATE DATABASE "{test.database}"'))
    os.environ["DATABASE_URL"] = test.render_as_string(hide_password=False)
    os.environ["SECRET_KEY"] = secrets.token_hex(32)
    log, server = open(OUT / "server.log", "w+", encoding="utf-8"), None
    try:
        from alembic import command
        from alembic.config import Config
        command.upgrade(Config(config.ROOT / "alembic.ini"), "head")
        from app import db
        from app.models import Meal, MenuItem, Staff
        from app.rules import orders, setup
        from sqlalchemy import select
        with db.Session() as s:
            setup.add_staff(s, name="Owner Sample", login="amma", password=PW, role="owner")
            s.commit()

        def many():
            rnd, want = random.Random(7), collections.Counter()
            with db.Session() as s:
                by, dinner = s.scalar(select(Staff).where(Staff.login == "amma")), s.scalar(select(Meal).where(Meal.name_en == "Dinner"))
                items = s.scalars(select(MenuItem).where(MenuItem.available)).all()
                for n in range(300):
                    who = orders.save_customer(s, None, name=f"Load {n}", phone=str(9100000000 + n), address="", pay_type="handover", band_id="")
                    q = {i.id: rnd.randint(1, 3) for i in items}
                    want.update({i.name_en: q[i.id] for i in items})
                    orders.place_order(s, by, who.id, slot_key=f"{db.now().date()}.{dinner.id}", items=q, handover="pickup", request_key=secrets.token_hex(16))
                s.commit()
            return dict(want)

        def sql(q):
            with db.engine.connect() as c:
                return c.scalar(text(q))
        server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(PORT)], cwd=config.ROOT, stdout=log, stderr=subprocess.STDOUT)
        import urllib.request
        for _ in range(60):
            try:
                urllib.request.urlopen(U + "/login")
                break
            except OSError:
                time.sleep(0.25)
        assert server.poll() is None, "the server did not start; is the port in use?"
        with sync_playwright() as p:
            day(p, sql, many)

        @case("P1", "The server's log has no phone numbers, names or private links, and no errors")
        def _():
            log.flush()
            t = (OUT / "server.log").read_text(encoding="utf-8")
            assert len(t.splitlines()) > 100 and "/r/..." in t
            for word in ("90000002", "Sample", "Traceback", " 500 "):
                assert word not in t, f"found {word}"
        db.engine.dispose()
    finally:
        if server:
            server.terminate()
            server.wait()
        log.close()
        with admin.connect() as c:
            c.execute(text(f'DROP DATABASE "{test.database}" WITH (FORCE)'))
        admin.dispose()


if __name__ == "__main__":
    live(sys.argv[2].rstrip("/")) if sys.argv[1:2] == ["--live"] else main()
    print(f"{sum(RESULTS)} of {len(RESULTS)} passed. Pictures: {OUT}")
    sys.exit(not all(RESULTS))
