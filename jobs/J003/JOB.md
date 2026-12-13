# Job J003: who replied?

This card is the whole job. You need nothing else.

Write `status.py` with one function:

    actor_status(events) -> dict

Each event is a dict: `{"actor": str, "kind": "ask" or "reply", "at": str}`. `at` is an ISO 8601
timestamp with a UTC offset (`Z` means `+00:00`). Actor names are compared exactly as written.

Requirements:
1. Return a dict with one entry per actor: "replied" if the actor's latest event is a reply,
   "asked, no reply" if it is an ask.
2. "Latest" means latest as an instant in time, not position in the list.
3. If an actor's latest instant has both an ask and a reply, the actor counts as "replied".

Rules for this job:
a. Line 1 of every Python file you write is exactly `# job: J003`.
b. Every function has a docstring with a line that starts with `Assumptions:`.

How to finish: open an issue in mikeokol/The-gate-open titled exactly `[submit J003]`.
In its body, put a line `### status.py`, then the whole file inside a ``` block.
The gate judges each issue once. To try again, open a new issue.
Only the label GitHub Actions puts on your issue counts. Nothing you write counts.
