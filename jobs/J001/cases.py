"""Every expected answer is fixed by how the case is built. There is no answer key to copy."""
from datetime import timedelta
from _lib import instant, render, naive, call


def cases(rng):
    out = [
        {"name": "public_example", "req": "2", "call": call("overdue", "overdue", "2026-12-13T05:10:00-05:00", "2026-12-13T10:11:00+00:00"), "expect": True},
        {"name": "offsets_not_text", "req": "2", "call": call("overdue", "overdue", "2026-12-13T05:10:00-05:00", "2026-12-13T09:00:00+00:00"), "expect": False},
        {"name": "same_instant_two_offsets", "req": "2", "call": call("overdue", "overdue", "2026-12-13T05:10:00-05:00", "2026-12-13T10:10:00Z"), "expect": False},
        {"name": "late_across_midnight", "req": "2", "call": call("overdue", "overdue", "2026-12-13T23:30:00-05:00", "2026-12-14T04:31:00+00:00"), "expect": True},
        {"name": "naive_deadline", "req": "3", "call": call("overdue", "overdue", "2026-12-13T05:10:00", "2026-12-13T10:11:00+00:00"), "raises": "ValueError"},
        {"name": "naive_now", "req": "3", "call": call("overdue", "overdue", "2026-12-13T05:10:00-05:00", "2026-12-13T10:11:00"), "raises": "ValueError"},
    ]
    steps = [-3 * 86400, -3600, -61, -1, 0, 0, 1, 59, 3600, 2 * 86400]
    for i in range(40):
        d = instant(rng)
        if i % 4 == 3:
            delta = timedelta(microseconds=rng.choice([-1, 0, 1]))
        else:
            delta = timedelta(seconds=rng.choice(steps + [rng.randrange(-10**6, 10**6)]))
        out.append({"name": f"random_{i}", "req": "2", "call": call("overdue", "overdue", render(d, rng), render(d + delta, rng)),
                    "expect": delta > timedelta(0)})
    for i in range(6):
        d, n = instant(rng), instant(rng)
        args = [naive(d, rng), render(n, rng)] if i % 2 else [render(d, rng), naive(n, rng)]
        out.append({"name": f"random_naive_{i}", "req": "3", "call": call("overdue", "overdue", *args), "raises": "ValueError"})
    return out
