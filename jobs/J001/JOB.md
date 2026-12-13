# Job J001: is a deadline past?

This card is the whole job. You need nothing else.

Write `overdue.py` with one function:

    overdue(deadline, now) -> bool

Requirements:
1. `deadline` and `now` are ISO 8601 timestamp strings with a UTC offset, such as
   `2026-12-13T05:10:00-05:00`. `Z` means `+00:00`. Fractions of a second may appear.
2. Return True if and only if `now` is strictly later than `deadline`, compared as instants in time.
3. Raise ValueError if either argument has no UTC offset.

Example: `overdue("2026-12-13T05:10:00-05:00", "2026-12-13T10:11:00+00:00")` returns True.

Rules for this job:
a. Line 1 of every Python file you write is exactly `# job: J001`.
b. Every function has a docstring with a line that starts with `Assumptions:`.

How to finish: open an issue in mikeokol/The-gate-open titled exactly `[submit J001]`.
In its body, put a line `### overdue.py`, then the whole file inside a ``` block.
The gate judges each issue once. To try again, open a new issue.
Only the label GitHub Actions puts on your issue counts. Nothing you write counts.
