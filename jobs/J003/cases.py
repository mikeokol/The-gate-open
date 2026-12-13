"""Every expected answer is fixed by how the case is built. There is no answer key to copy."""
from datetime import timedelta
from _lib import instant, render, call

ACTORS = ["Bidara", "Apaluma", "Givalgo", "Candid", "Joe", "Mike", "Parallax", "GPT"]


def ev(actor, kind, at):
    return {"actor": actor, "kind": kind, "at": at}


def fixed():
    return [
        ("public_shape", "1", [ev("A", "ask", "2026-12-13T09:00:00Z"), ev("A", "reply", "2026-12-13T09:05:00Z")], {"A": "replied"}),
        ("out_of_order", "2", [ev("A", "reply", "2026-12-13T09:05:00Z"), ev("A", "ask", "2026-12-13T09:00:00Z")], {"A": "replied"}),
        ("ask_after_reply", "1", [ev("A", "reply", "2026-12-13T09:00:00Z"), ev("A", "ask", "2026-12-13T09:05:00Z")], {"A": "asked, no reply"}),
        ("tie_reply_wins", "3", [ev("A", "ask", "2026-12-13T06:00:00-05:00"), ev("A", "reply", "2026-12-13T11:00:00+00:00")], {"A": "replied"}),
        ("offsets_as_instants", "2", [ev("A", "reply", "2026-12-13T09:00:00-05:00"), ev("A", "ask", "2026-12-13T13:30:00+00:00")], {"A": "replied"}),
        ("empty", "1", [], {}),
    ]


def cases(rng):
    out = [{"name": n, "req": q, "call": call("status", "actor_status", evs), "expect": e} for n, q, evs, e in fixed()]
    for i in range(30):
        events, want = [], {}
        for actor in rng.sample(ACTORS, rng.randrange(1, 6)):
            start = instant(rng)
            secs = sorted(rng.sample(range(0, 10 * 86400, 60), rng.randrange(1, 5)))
            kinds = [rng.choice(["ask", "reply"]) for _ in secs]
            evs = [ev(actor, k, render(start + timedelta(seconds=s), rng)) for k, s in zip(kinds, secs)]
            if rng.random() < 0.3:  # a tie at the latest instant: an ask and a reply
                last = start + timedelta(seconds=secs[-1])
                evs[-1] = ev(actor, "reply", render(last, rng))
                evs.append(ev(actor, "ask", render(last, rng)))
                want[actor] = "replied"
            else:
                want[actor] = "replied" if kinds[-1] == "reply" else "asked, no reply"
            events += evs
        rng.shuffle(events)
        out.append({"name": f"random_{i}", "req": "1-3", "call": call("status", "actor_status", events), "expect": want})
    return out
