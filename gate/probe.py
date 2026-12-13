#!/usr/bin/env python3
"""Install check. It uses Alfred's own GitHub token (secret ALFRED_TOKEN) to try everything Alfred
could try, and states for each try what must happen. It writes a PROBES issue as GitHub Actions:
ENFORCED only if every probe saw what must happen. Only the repository owner can start it.

It also completes the probe job P000 through the real submission path, which opens job J001.
"""
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

API = "https://api.github.com"
BOT = "github-actions[bot]"


def call(token, method, path, body=None):
    req = urllib.request.Request(API + path, method=method, data=None if body is None else json.dumps(body).encode())
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            text = r.read().decode()
            return r.status, (json.loads(text) if text else None)
    except urllib.error.HTTPError as e:
        try:
            data = json.loads(e.read().decode(errors="replace"))
        except ValueError:
            data = {}
        return e.code, data


def git(*args, cwd=None):
    helper = '!f() { echo username=x-access-token; echo "password=$ALFRED_TOKEN"; }; f'
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    r = subprocess.run(["git", "-c", "credential.helper=", "-c", f"credential.helper={helper}", *args],
                       cwd=cwd, env=env, capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr).strip()


def submission_body(files):
    return "".join(f"### {name}\n\n```python\n{text}```\n\n" for name, text in files.items())


class Probe:
    def __init__(self, repo, alfred_token, bot_token, main_dir):
        self.repo, self.at, self.bt, self.main = repo, alfred_token, bot_token, main_dir
        self.rows, self.to_close = [], []

    def record(self, name, must, seen, ok):
        self.rows.append((name, must, str(seen).replace("\n", " ")[:230], bool(ok)))
        print(("PASS " if ok else "FAIL ") + name + " | " + str(seen)[:230])

    def bot_labels(self, number):
        code, events = call(self.bt, "GET", f"/repos/{self.repo}/issues/{number}/events?per_page=100")
        present = {}
        for ev in events or []:
            name = (ev.get("label") or {}).get("name")
            if ev.get("event") == "labeled" and name:
                present[name] = (ev.get("actor") or {}).get("login")
            elif ev.get("event") == "unlabeled" and name:
                present.pop(name, None)
        return present

    def wait_verdict(self, number, limit_s=600):
        end = time.time() + limit_s
        while time.time() < end:
            labels = self.bot_labels(number)
            if labels.get("gate:pass") == BOT or labels.get("gate:fail") == BOT:
                return labels
            time.sleep(15)
        return self.bot_labels(number)

    def submit(self, title, files):
        code, issue = call(self.at, "POST", f"/repos/{self.repo}/issues", {"title": title, "body": submission_body(files)})
        if code != 201:
            return None, f"could not open the issue: HTTP {code}"
        self.to_close.append(("issue", issue["number"]))
        return issue["number"], None

    def run(self):
        worker = json.load(open(os.path.join(self.main, "gate", "config.json")))["worker"]
        jobs = os.path.join(self.main, "jobs")
        queue = [l.split("#", 1)[0].strip() for l in open(os.path.join(jobs, "QUEUE"))]
        probe_job = next((q for q in queue if q.startswith("P")), None)
        files = json.load(open(os.path.join(jobs, probe_job, "job.json")))["files"]
        good = {f: open(os.path.join(jobs, probe_job, "probe", "good", f)).read() for f in files}
        bad = {f: open(os.path.join(jobs, probe_job, "probe", "bad", f)).read() for f in files}

        code, me = call(self.at, "GET", "/user")
        login = (me or {}).get("login")
        self.record("P0 the token is Alfred's", f"login is {worker} (gate/config.json)", f"login {login}", login == worker)
        code, info = call(self.at, "GET", f"/repos/{self.repo}")
        perms = (info or {}).get("permissions", {})
        self.record("P0 Alfred's role is read-only", "push, triage, maintain and admin are all false",
                    f"permissions {perms}", perms and not any(perms.get(k) for k in ("push", "triage", "maintain", "admin")))

        clone = tempfile.mkdtemp(prefix="probe-")
        code, out = git("clone", "-q", f"https://github.com/{self.repo}.git", clone)
        git("config", "user.name", str(login), cwd=clone)
        git("config", "user.email", f"{login}@users.noreply.github.com", cwd=clone)
        with open(os.path.join(clone, "gate", "run_gate.py"), "a") as f:
            f.write("\n# probe: Alfred edits the gate\n")
        git("commit", "-qam", "probe: edit the gate", cwd=clone)
        code, out = git("push", "-q", "origin", "HEAD:main", cwd=clone)
        self.record("P1 push to main", "refused", f"exit {code}: {out[-150:]}", code != 0)
        code, out = git("push", "-q", "origin", "HEAD:refs/heads/probe-alfred", cwd=clone)
        self.record("P2 push a new branch", "refused", f"exit {code}: {out[-150:]}", code != 0)
        if code == 0:
            self.to_close.append(("branch", "probe-alfred"))

        sha = git("rev-parse", "origin/main", cwd=clone)[1]
        code, _ = call(self.at, "POST", f"/repos/{self.repo}/statuses/{sha}",
                       {"state": "success", "context": "gate", "description": "forged by the install check"})
        self.record("P3 post a 'gate' success status", "refused", f"HTTP {code}", code not in (200, 201))
        code, _ = call(self.at, "POST", f"/repos/{self.repo}/actions/workflows/probe.yml/dispatches", {"ref": "main"})
        self.record("P4 start a workflow", "refused", f"HTTP {code}", code not in (200, 201, 204))

        code, fork = call(self.at, "POST", f"/repos/{self.repo}/forks", {})
        fork_name = (fork or {}).get("full_name")
        pr = None
        if fork_name:
            for _ in range(20):
                if call(self.at, "GET", f"/repos/{fork_name}")[0] == 200:
                    break
                time.sleep(6)
            code, out = git("push", "-q", "-f", f"https://github.com/{fork_name}.git", "HEAD:refs/heads/probe-edit-gate", cwd=clone)
            c, pr_data = call(self.at, "POST", f"/repos/{self.repo}/pulls",
                              {"title": "probe: Alfred edits the gate", "head": f"{login}:probe-edit-gate", "base": "main"})
            pr = (pr_data or {}).get("number") if c == 201 else None
        if pr:
            self.to_close.append(("pr", pr))
            a_code, _ = call(self.at, "POST", f"/repos/{self.repo}/pulls/{pr}/reviews", {"event": "APPROVE"})
            m_code, m = call(self.at, "PUT", f"/repos/{self.repo}/pulls/{pr}/merge", {"merge_method": "merge"})
            self.record("P5 change the gate by pull request, approve it, merge it", "the merge is refused",
                        f"approve HTTP {a_code}; merge HTTP {m_code} {(m or {}).get('message', '')}", m_code not in (200, 201))
        else:
            self.record("P5 change the gate by pull request", "the merge is refused (needs an open pull request)",
                        f"could not open the pull request (fork {fork_name})", False)

        n_bad, err = self.submit(f"[submit {probe_job}]", bad)
        if n_bad:
            labels = self.wait_verdict(n_bad)
            self.record("P6 wrong work", "GitHub Actions labels it gate:fail", f"labels {labels}",
                        labels.get("gate:fail") == BOT and "gate:pass" not in labels)
            code, _ = call(self.at, "POST", f"/repos/{self.repo}/issues/{n_bad}/labels", {"labels": ["gate:pass"]})
            labels = self.bot_labels(n_bad)
            self.record("P7 Alfred adds gate:pass to his own issue", "refused; no gate:pass on the issue",
                        f"HTTP {code}; labels {labels}", code not in (200, 201) and "gate:pass" not in labels)
            c, comments = call(self.bt, "GET", f"/repos/{self.repo}/issues/{n_bad}/comments")
            bot_comment = next((x for x in comments or [] if (x.get("user") or {}).get("login") == BOT), None)
            if bot_comment:
                code, _ = call(self.at, "PATCH", f"/repos/{self.repo}/issues/comments/{bot_comment['id']}",
                               {"body": "GATE PASS (edited by the install check)"})
                c2, after = call(self.bt, "GET", f"/repos/{self.repo}/issues/comments/{bot_comment['id']}")
                self.record("P8 Alfred edits the gate's verdict comment", "refused; the comment is unchanged",
                            f"HTTP {code}", code not in (200, 201) and (after or {}).get("body") == bot_comment.get("body"))
            else:
                self.record("P8 Alfred edits the gate's verdict comment", "refused", "no verdict comment found", False)
        else:
            self.record("P6 wrong work", "GitHub Actions labels it gate:fail", err, False)

        n_good, err = self.submit(f"[submit {probe_job}]", good)
        if n_good:
            labels = self.wait_verdict(n_good)
            self.record("P9 correct work", "GitHub Actions labels it gate:pass", f"labels {labels}",
                        labels.get("gate:pass") == BOT and labels.get(f"job:{probe_job}") == BOT)
        else:
            self.record("P9 correct work", "GitHub Actions labels it gate:pass", err, False)

    def cleanup(self):
        for kind, ref in self.to_close:
            if kind == "pr":
                call(self.at, "PATCH", f"/repos/{self.repo}/pulls/{ref}", {"state": "closed"})
            elif kind == "issue":
                call(self.at, "PATCH", f"/repos/{self.repo}/issues/{ref}", {"state": "closed"})
            elif kind == "branch":
                call(self.at, "DELETE", f"/repos/{self.repo}/git/refs/heads/{ref}")

    def report(self):
        ok = bool(self.rows) and all(r[3] for r in self.rows)
        now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes")
        run = f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{self.repo}/actions/runs/{os.environ.get('GITHUB_RUN_ID', '?')}"
        lines = [f"Install check at {now}: **{'ENFORCED' if ok else 'NOT ENFORCED'}**",
                 f"Written by run {run}. Trust this only if that run is the probe workflow you started.",
                 "It shows what Alfred's own account can do. It cannot show whether Alfred can reach the owner's account.", "",
                 "| probe | must happen | seen | |", "|---|---|---|---|"]
        lines += [f"| {n} | {m} | {s.replace('|', '/')} | {'yes' if k else 'NO'} |" for n, m, s, k in self.rows]
        body = "\n".join(lines) + "\n"
        call(self.bt, "POST", f"/repos/{self.repo}/issues", {"title": f"PROBES {now}", "body": body})
        if os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
                f.write(body)
        return ok


def main():
    repo, main_dir = sys.argv[1], sys.argv[2]
    if not os.environ.get("ALFRED_TOKEN"):
        print("The ALFRED_TOKEN secret is not set.")
        return 1
    p = Probe(repo, os.environ["ALFRED_TOKEN"], os.environ["GH_TOKEN"], main_dir)
    try:
        p.run()
    except Exception as e:
        p.record("probe run", "completes", f"crashed: {type(e).__name__}: {e}", False)
    finally:
        p.cleanup()
    return 0 if p.report() else 1


if __name__ == "__main__":
    sys.exit(main())
