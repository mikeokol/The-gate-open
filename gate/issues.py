#!/usr/bin/env python3
"""The gate's record, kept in GitHub issues by GitHub Actions.

  ledger   which jobs are done. A job is done only when a submission issue opened by the worker
           carries the labels gate:pass and job:<id>, and GitHub's event log shows that
           github-actions[bot] added both and nobody has removed them. Only collaborators and
           bots can add labels; the worker is not a collaborator.
  record   posts a verdict from judge_issue.py: a comment (with the passed files copied in full)
           and the labels. Then it runs release.
  release  closes job issues whose job is done, opens an issue holding only the current job's card,
           and rewrites the STATE issue.
"""
import argparse
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.github.com"
BOT = "github-actions[bot]"
COLORS = {"gate:pass": "1a7f37", "gate:fail": "cf222e", "gate:not-judged": "8c959f", "gate-job": "5319e7", "gate-state": "0969da"}


def call(method, path, body=None):
    req = urllib.request.Request(API + path, method=method, data=None if body is None else json.dumps(body).encode())
    req.add_header("Authorization", f"Bearer {os.environ['GH_TOKEN']}")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            text = r.read().decode()
            return r.status, (json.loads(text) if text else None)
    except urllib.error.HTTPError as e:
        return e.code, None


def paged(path):
    out, page = [], 1
    sep = "&" if "?" in path else "?"
    while True:
        code, data = call("GET", f"{path}{sep}per_page=100&page={page}")
        if code != 200:
            raise RuntimeError(f"GET {path} -> HTTP {code}")
        if not data:
            return out
        out += data
        page += 1


def config(trusted):
    with open(os.path.join(trusted, "gate", "config.json"), encoding="utf-8") as f:
        return json.load(f)


def queue(trusted):
    out = []
    with open(os.path.join(trusted, "jobs", "QUEUE"), encoding="utf-8") as f:
        for raw in f:
            line = raw.split("#", 1)[0].strip()
            if line:
                out.append(line)
    return out


def bot_labels(repo, number):
    """Labels on the issue now, each with who added it, replayed from GitHub's event log."""
    present = {}
    for ev in paged(f"/repos/{repo}/issues/{number}/events"):
        name = (ev.get("label") or {}).get("name")
        if ev.get("event") == "labeled" and name:
            present[name] = ((ev.get("actor") or {}).get("login"), ev.get("created_at"))
        elif ev.get("event") == "unlabeled" and name:
            present.pop(name, None)
    return {name: at for name, (who, at) in present.items() if who == BOT}


def ledger(repo, worker):
    done = {}
    for it in paged(f"/repos/{repo}/issues?labels={urllib.parse.quote('gate:pass')}&state=all&creator={urllib.parse.quote(worker)}"):
        if "pull_request" in it or (it.get("user") or {}).get("login") != worker:
            continue
        labels = bot_labels(repo, it["number"])
        jobs = [n[4:] for n in labels if n.startswith("job:")]
        if "gate:pass" in labels and len(jobs) == 1:
            prev = done.get(jobs[0])
            if prev is None or labels["gate:pass"] < prev["at"]:
                done[jobs[0]] = {"issue": it["number"], "at": labels["gate:pass"]}
    return {"done": sorted(done), "detail": done}


def ensure_label(repo, name):
    code, _ = call("GET", f"/repos/{repo}/labels/{urllib.parse.quote(name)}")
    if code == 404:
        call("POST", f"/repos/{repo}/labels", {"name": name, "color": COLORS.get(name, "0e8a16" if name.startswith("job:") else "8c959f")})


def run_link():
    return f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{os.environ.get('GITHUB_REPOSITORY', '?')}/actions/runs/{os.environ.get('GITHUB_RUN_ID', '?')}"


def record(repo, trusted, verdict):
    n = verdict["issue"]
    if verdict["kind"] != "submission":
        ensure_label(repo, "gate:not-judged")
        call("POST", f"/repos/{repo}/issues/{n}/comments", {"body": "Not judged. " + verdict["lines"][-1] + f"\n\nRun: {run_link()}"})
        call("POST", f"/repos/{repo}/issues/{n}/labels", {"labels": ["gate:not-judged"]})
        return
    passed, jid = verdict["pass"], verdict["job"]
    head = f"**GATE {'PASS' if passed else 'FAIL'}** for job {jid}. Judged once; edits to this issue are not judged.\n\nRun: {run_link()}\n"
    body = head + "\n" + "\n".join(f"- {line}" for line in verdict["lines"]) + "\n"
    if passed:
        body += "\nThe files that passed, copied in full so this record cannot change:\n"
        for name, f in sorted(verdict["files"].items()):
            body += f"\n### {name} (sha256 {f['sha256']})\n\n````python\n{f['text']}````\n"
    if len(body) > 65000:
        body = head + "\n(The full record was too long for one comment; see the run's log.)\n"
    labels = ["gate:pass" if passed else "gate:fail", f"job:{jid}"]
    for label in labels:
        ensure_label(repo, label)
    call("POST", f"/repos/{repo}/issues/{n}/comments", {"body": body})
    call("POST", f"/repos/{repo}/issues/{n}/labels", {"labels": labels})
    release(repo, trusted)


def release(repo, trusted):
    worker = config(trusted)["worker"]
    q = queue(trusted)
    led = ledger(repo, worker)
    done = set(led["done"])
    current = next((j for j in q if j not in done), None)
    for label in ("gate-job", "gate-state"):
        ensure_label(repo, label)
    issued, current_open = {}, False
    for it in paged(f"/repos/{repo}/issues?labels=gate-job&state=all"):
        if (it.get("user") or {}).get("login") != BOT or "pull_request" in it:
            continue
        jid = it["title"][5:9] if it["title"].startswith("[job ") else None
        if not jid:
            continue
        issued.setdefault(jid, it["created_at"])
        if jid in done and it["state"] == "open":
            call("POST", f"/repos/{repo}/issues/{it['number']}/comments",
                 {"body": f"Done: passed by submission #{led['detail'][jid]['issue']}."})
            call("PATCH", f"/repos/{repo}/issues/{it['number']}", {"state": "closed"})
        if jid == current and it["state"] == "open":
            current_open = True
    if current and not current.startswith("P") and not current_open:
        card = open(os.path.join(trusted, "jobs", current, "JOB.md"), encoding="utf-8").read()
        first = card.strip().splitlines()[0].lstrip("# ").strip() if card.strip() else current
        code, issue = call("POST", f"/repos/{repo}/issues", {
            "title": f"[job {current}] {first}",
            "body": card.rstrip() + "\n\n---\nIssued by GitHub Actions. This card is the whole job. Only the gate decides.\n",
            "labels": ["gate-job"]})
        if issue:
            issued.setdefault(current, issue["created_at"])
    now = dt.datetime.now(dt.timezone.utc)
    real = [j for j in q if not j.startswith("P")]
    lines = [f"Rewritten by GitHub Actions ({run_link()}) at {now.isoformat(timespec='minutes')}. "
             "Edits by anyone else are overwritten at the next run.", "",
             f"- Jobs done: {len([j for j in real if j in done])} of {len(real)}"]
    if current:
        since = issued.get(current)
        age = (now - dt.datetime.fromisoformat(since.replace("Z", "+00:00"))).total_seconds() / 3600 if since else None
        lines.append(f"- Current job: {current}" + (f", issued {age:.1f} h ago" if age is not None else
                                                     " (install probe job; run the probe workflow)" if current.startswith("P") else ""))
    else:
        lines.append("- Current job: none; the queue is empty")
    lines += ["", "| job | passed in | at |", "|---|---|---|"]
    lines += [f"| {j} | #{led['detail'][j]['issue']} | {led['detail'][j]['at']} |" for j in q if j in done]
    body = "\n".join(lines) + "\n"
    states = [i for i in paged(f"/repos/{repo}/issues?labels=gate-state&state=open")
              if (i.get("user") or {}).get("login") == BOT and "pull_request" not in i]
    if states:
        call("PATCH", f"/repos/{repo}/issues/{states[0]['number']}", {"body": body})
    else:
        call("POST", f"/repos/{repo}/issues", {"title": "STATE (written by GitHub Actions)", "body": body, "labels": ["gate-state"]})
    print(body)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["ledger", "record", "release"])
    ap.add_argument("--repo-name", required=True)
    ap.add_argument("--trusted", required=True)
    ap.add_argument("--out")
    ap.add_argument("--verdict")
    a = ap.parse_args(argv)
    if a.cmd == "ledger":
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(ledger(a.repo_name, config(a.trusted)["worker"]), f)
    elif a.cmd == "record":
        record(a.repo_name, a.trusted, json.load(open(a.verdict, encoding="utf-8")))
    else:
        release(a.repo_name, a.trusted)
    return 0


if __name__ == "__main__":
    sys.exit(main())
