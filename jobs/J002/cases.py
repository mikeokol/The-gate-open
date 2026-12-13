"""Every expected answer is fixed by how the case is built. There is no answer key to copy."""
from datetime import timedelta
from _lib import instant, render, call

NAMES = ["Ana", "Ben", "Chidi", "Dana", "Eli", "Fatou", "Gus", "Hana", "Ivo", "Jade", "Kofi", "Lena"]


def vary(s, rng):
    s = "".join(ch.upper() if rng.random() < 0.3 else ch for ch in s)
    return " " * rng.randrange(3) + s + " " * rng.randrange(3)


def row(name, email, answer, t, rng):
    return {"name": vary(name, rng), "email": vary(email, rng), "attending": answer, "submitted_at": render(t, rng)}


def fixed():
    base = "2026-12-13T09:00:00"
    r = lambda n, e, a, at: {"name": n, "email": e, "attending": a, "submitted_at": at}
    return [
        ("shared_email_two_guests", "1", [r("Ana", "fam@x.com", "yes", base + "Z"), r("Ben", "fam@x.com", "yes", base + "Z")], 2),
        ("latest_says_no", "2", [r("Ana", "a@x.com", "yes", base + "Z"), r("Ana", "a@x.com", "no", "2026-12-13T09:05:00Z")], 0),
        ("latest_by_time_not_list", "2", [r("Ana", "a@x.com", "no", "2026-12-13T09:05:00Z"), r("Ana", "a@x.com", "yes", base + "Z")], 0),
        ("case_and_space_same_guest", "1", [r("Ana", "a@x.com", "no", base + "Z"), r("  ANA ", " A@X.COM", "yes", "2026-12-13T09:05:00Z")], 1),
        ("offsets_as_instants", "2", [r("Ana", "a@x.com", "yes", "2026-12-13T09:00:00-05:00"), r("Ana", "a@x.com", "no", "2026-12-13T13:30:00+00:00")], 1),
        ("empty", "3", [], 0),
    ]


def cases(rng):
    out = [{"name": n, "req": q, "call": call("headcount", "headcount", rows), "expect": e} for n, q, rows, e in fixed()]
    for i in range(30):
        rows, coming = [], 0
        names = rng.sample(NAMES, rng.randrange(1, 7))
        shared = f"house{rng.randrange(100)}@example.org"
        for k, name in enumerate(names):
            email = shared if k < 2 and rng.random() < 0.5 else f"{name.lower()}{rng.randrange(100)}@example.org"
            times = sorted(rng.sample(range(0, 30 * 86400, 60), rng.randrange(1, 5)))
            start = instant(rng)
            answers = [rng.choice(["yes", "no"]) for _ in times]
            coming += answers[-1] == "yes"
            rows += [row(name, email, a, start + timedelta(seconds=s), rng) for a, s in zip(answers, times)]
        rng.shuffle(rows)
        out.append({"name": f"random_{i}", "req": "1-3", "call": call("headcount", "headcount", rows), "expect": coming})
    return out
