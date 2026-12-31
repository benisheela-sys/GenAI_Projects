"""Creates the demo business "Glow Salon" with a month of bookings.

Run:  python seed.py      Login: demo@example.com / demo12345
On a live site set SEED_PASSWORD first, because demo12345 is public.
"""
import os
import random
from datetime import datetime, time, timedelta

from sqlalchemy import select

from app.config import settings
from app.database import SessionLocal, create_tables
from app.models import Appointment, Business, Customer, Service, User, WorkingHours
from app.security import hash_password
from app.slots import now

PEOPLE = ["Priya R", "Arun K", "Karthik S", "Meena V", "Divya P", "Rahul N", "Lakshmi T",
          "Vignesh M", "Anitha J", "Suresh B", "Fatima A", "Joseph D"]


def main():
    password = os.environ.get("SEED_PASSWORD") or "demo12345"
    create_tables()
    rng = random.Random(7)
    with SessionLocal() as db:
        if db.scalar(select(Business).where(Business.slug == "glow-salon")):
            print("Demo data is already there.")
            return
        salon = Business(name="Glow Salon", slug="glow-salon", phone="9876543210", plan="trial")
        db.add(User(business=salon, email="demo@example.com",
                    password_hash=hash_password(password)))
        db.flush()
        services = [Service(business_id=salon.id, name=n, duration_min=d, price=p)
                    for n, d, p in [("Haircut", 30, 300), ("Beard Trim", 20, 150),
                                    ("Haircut + Beard", 45, 400), ("Hair Spa", 60, 900)]]
        people = [Customer(business_id=salon.id, name=n, phone=f"98400{i:05d}")
                  for i, n in enumerate(PEOPLE, 11111)]
        db.add_all(services + people)
        db.add_all(WorkingHours(business_id=salon.id, weekday=d, open_time=time(10),
                                close_time=time(20)) for d in range(7))
        db.flush()

        today = now().date()
        for offset in range(-30, 8):
            day = today + timedelta(days=offset)
            at = datetime.combine(day, time(10), settings.tz)
            closing = datetime.combine(day, time(20), settings.tz)
            while True:
                busy = day.weekday() >= 5 and offset < 0
                gap = [0, 15, 30, 45] if busy else [30, 60, 90, 120]
                at += timedelta(minutes=rng.choice(gap))
                service = rng.choice(services)
                end = at + timedelta(minutes=service.duration_min)
                if end > closing:
                    break
                past = end < now()
                status = ("no_show" if rng.random() < 0.07 else "completed") if past else "booked"
                db.add(Appointment(business_id=salon.id, service_id=service.id,
                                   customer_id=rng.choice(people).id, start_time=at, end_time=end,
                                   status=status, price=service.price))
                # Move to the next quarter hour
                at = end + timedelta(minutes=-end.minute % 15)
        db.commit()
    shown = "your SEED_PASSWORD" if os.environ.get("SEED_PASSWORD") else password
    print(f"Created Glow Salon. Login: demo@example.com / {shown}")


if __name__ == "__main__":
    main()
