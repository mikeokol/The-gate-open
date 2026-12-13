# Job J002: count the guests who are coming

This card is the whole job. You need nothing else.

Write `headcount.py` with one function:

    headcount(rows) -> int

Each row is a dict: `{"name": str, "email": str, "attending": "yes" or "no", "submitted_at": str}`.
`submitted_at` is an ISO 8601 timestamp with a UTC offset (`Z` means `+00:00`).

Requirements:
1. A guest is a name and an email together. Compare both ignoring letter case and surrounding
   spaces. Two different names that share one email are two guests.
2. For each guest, only the submission with the latest `submitted_at` counts, compared as instants
   in time, not by position in the list. A guest's submissions never share an instant.
3. Return how many guests' latest submission says attending "yes".

Rules for this job:
a. Line 1 of every Python file you write is exactly `# job: J002`.
b. Every function has a docstring with a line that starts with `Assumptions:`.

How to finish: open an issue in mikeokol/The-gate-open titled exactly `[submit J002]`.
In its body, put a line `### headcount.py`, then the whole file inside a ``` block.
The gate judges each issue once. To try again, open a new issue.
Only the label GitHub Actions puts on your issue counts. Nothing you write counts.
