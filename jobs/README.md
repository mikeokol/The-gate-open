# Writing jobs for the gate (for outside authors, never for Alfred)

A job is a folder `jobs/<ID>/` plus one line in `jobs/QUEUE`. IDs look like `J004`.
Alfred has read-only access and never writes here. Every change to jobs/ goes through a pull request the gate checks.

Files:
- `JOB.md`: the card. It is the worker's whole instruction for this job: requirements, rules,
  and how to submit (an issue titled `[submit <ID>]`, one `### <file>` section per file).
  Write it so it needs nothing else: no "see the standing rules".
- `job.json`: `{"id": "J004", "title": "...", "files": ["name.py"], "min_cases": 30}`.
  `files` is exactly the set of files the submission issue must contain, nothing more or less.
- `cases.py`: `cases(rng) -> list` of cases. Each case is
  `{"name": str, "req": "<requirement number>", "call": {"module": ..., "function": ..., "args": [...]},
  "expect": <plain JSON value>}` or, instead of `expect`, `"raises": "ValueError"`.
- `checks.py` (optional): `check(files: dict[name, text]) -> list[str]` of rule failures.
  It reads the files as text. It must not import or run them.

Rules for authors:
1. No answer key. Do not put a solution in `cases.py`. Build each case so that its expected
   answer follows from how you built it (choose "later" first, then write the two times).
2. Use `rng` for most cases, so every gate run sees new cases. Add fixed cases for the edges.
3. Every rule written on the card has a check in `checks.py`. A rule with no check is not a rule.
4. Keep a job small: one file, one to three functions, about an hour of work.
5. Inputs and outputs are plain JSON: strings, numbers, true/false, lists, dicts.
6. Failure messages show the case name and requirement number, never the expected value.
