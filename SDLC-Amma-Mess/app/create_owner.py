"""Add an owner login: python -m app.create_owner"""
from getpass import getpass

from .db import Session
from .i18n import TEXT
from .rules.common import RuleError
from .rules.setup import add_staff


def main():
    name, login = input("Your name: "), input("Login (small letters and numbers): ")
    password = getpass("Password (8 or more characters, not shown): ")
    if password != getpass("Same password again: "):
        raise SystemExit("The passwords are different. Nothing was saved.")
    with Session() as s:
        try:
            add_staff(s, name=name, login=login, password=password, role="owner")
            s.commit()
        except RuleError as refused:
            raise SystemExit(TEXT[refused.code][0])
    print("Done. You can sign in now.")


if __name__ == "__main__":
    main()
