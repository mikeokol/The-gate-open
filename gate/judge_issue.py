#!/usr/bin/env python3
"""Judges one submission. A submission is an issue titled "[submit <job id>]" whose body holds,
for each file the job names, a line "### <file name>" followed by the whole file in a ``` block.

This runs from main's checkout, with no GitHub token in its environment. The submitted code
runs as the 'nobody' user and never sees an expected answer. It writes a verdict file; a later
step posts it. Each issue is judged once. To try again, open a new issue.
"""
import argparse
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # gate/, from main
import run_gate as g  # noqa: E402

TITLE = re.compile(r"\[submit ([A-Z][0-9]{3})\]")
HEADING = re.compile(r"^###\s+(\S+)\s*$")
FENCE = re.compile(r"^(`{3,})[\w.+-]*\s*$")


def parse_files(body):
    lines = (body or "").replace("\r\n", "\n").split("\n")
    files, i = {}, 0
    while i < len(lines):
        m = HEADING.match(lines[i])
        if not m:
            i += 1
            continue
        name = m.group(1)
        i += 1
        while i < len(lines) and not lines[i].strip():
            i += 1
        f = FENCE.match(lines[i]) if i < len(lines) else None
        if not f:
            raise g.GateError(f"'### {name}' must be followed by the file in a ``` block")
        ticks, i = f.group(1), i + 1
        start = i
        while i < len(lines) and lines[i].rstrip() != ticks:
            i += 1
        if i >= len(lines):
            raise g.GateError(f"the ``` block for {name} is not closed")
        if name in files:
            raise g.GateError(f"{name} appears twice")
        files[name] = "\n".join(lines[start:i]) + "\n"
        i += 1
    return files


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--event", required=True, help="the issues event payload")
    ap.add_argument("--trusted", required=True, help="main's checkout")
    ap.add_argument("--ledger", required=True, help="jobs already passed, from issues.py ledger")
    ap.add_argument("--out", required=True)
    ap.add_argument("--child-prefix", default="")
    ap.add_argument("--child-python", default="/usr/bin/python3")
    ap.add_argument("--child-timeout", type=int, default=g.CHILD_TIMEOUT_S)
    ap.add_argument("--seed", type=int, default=None, help="testing only")
    a = ap.parse_args(argv)

    issue = json.load(open(a.event, encoding="utf-8"))["issue"]
    seed = a.seed if a.seed is not None else int.from_bytes(os.urandom(8), "big")
    v = {"issue": issue["number"], "author": (issue.get("user") or {}).get("login"), "title": issue.get("title", ""),
         "kind": "ignored", "job": None, "current": None, "pass": False, "lines": [f"seed {seed}"], "files": {}}
    fails = []
    try:
        with open(os.path.join(a.trusted, "gate", "config.json"), encoding="utf-8") as f:
            worker = json.load(f)["worker"]
        m = TITLE.fullmatch(v["title"].strip())
        if not m:
            v["lines"].append("not a submission: the title must be exactly [submit <job id>]")
        elif v["author"] != worker:
            v["lines"].append(f"not judged: only submissions from {worker} are judged")
        else:
            v["kind"], v["job"] = "submission", m.group(1)
            jobs = os.path.join(a.trusted, "jobs")
            done = set(json.load(open(a.ledger, encoding="utf-8"))["done"])
            current = next((j for j in g.read_queue(jobs) if j not in done), None)
            v["current"] = current
            if current is None:
                raise g.GateError("no job is open")
            if v["job"] != current:
                raise g.GateError(f"{v['job']} is not the current job; the current job is {current}")
            spec, cases_mod, checks_mod = g.load_job(jobs, current)
            texts = parse_files(issue.get("body"))
            g.validate_texts(current, spec, texts)
            v["files"] = {n: {"sha256": hashlib.sha256(t.encode("utf-8")).hexdigest(), "text": t} for n, t in texts.items()}
            prefix = g.shlex.split(a.child_prefix)
            fails += g.run_job(current, spec, cases_mod, checks_mod, texts, seed, prefix,
                               a.child_python, a.child_timeout, v["lines"])
    except g.GateError as e:
        fails.append(str(e))
    except Exception as e:  # anything unexpected fails closed
        fails.append(f"gate error: {type(e).__name__}: {str(e)[:200]}")
    v["lines"] += fails
    v["pass"] = v["kind"] == "submission" and not fails
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(v, f)
    print(("GATE PASS" if v["pass"] else "GATE FAIL" if v["kind"] == "submission" else "NOT JUDGED"))
    print("\n".join(v["lines"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
