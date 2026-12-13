"""Shared helpers for job cases. Trusted code: it lives on main and only Mike can change it."""
from datetime import datetime, timedelta, timezone

OFFSETS = [-12 * 60, -9 * 60 - 30, -5 * 60, -3 * 60 - 30, 0, 60, 5 * 60 + 30, 5 * 60 + 45, 9 * 60, 14 * 60]
START = datetime(2020, 1, 1, tzinfo=timezone.utc)
SPAN_S = 11 * 365 * 86400


def instant(rng):
    return START + timedelta(seconds=rng.randrange(SPAN_S), microseconds=rng.choice([0, 0, 0, rng.randrange(1, 10**6)]))


def render(t, rng, offset=None):
    """The same instant written in a random UTC offset. Offset 0 is sometimes written as Z."""
    off = rng.choice(OFFSETS) if offset is None else offset
    s = t.astimezone(timezone(timedelta(minutes=off))).isoformat()
    if off == 0 and rng.random() < 0.4:
        s = s[:-6] + "Z"
    return s


def naive(t, rng):
    return t.astimezone(timezone(timedelta(minutes=rng.choice(OFFSETS)))).replace(tzinfo=None).isoformat()


def call(module, function, *args):
    return {"module": module, "function": function, "args": list(args)}
