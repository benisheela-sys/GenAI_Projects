"""Checks shared by all rules."""
import re


class RuleError(Exception):
    """code is a message key in i18n.py."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def clean_text(raw, limit, code):
    text = " ".join((raw or "").split())
    if not text or len(text) > limit or "\x00" in text:
        raise RuleError(code)
    return text


def whole(raw, low, high, code):
    raw = str(raw).strip()
    if not re.fullmatch(r"[0-9]{1,9}", raw) or not low <= int(raw) <= high:
        raise RuleError(code)
    return int(raw)


def load(s, model, row_id):
    row = s.get(model, row_id, with_for_update=True, populate_existing=True) if 0 < row_id < 2**31 else None
    if row is None:
        raise RuleError("err_missing")
    return row
