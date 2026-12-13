#!/usr/bin/env python3
"""The gate's shared judging code, and the gate for pull requests.

Work is submitted as an issue and judged by judge_issue.py, which uses the functions here:
the submitted files run as the 'nobody' user, in a separate process that is given the inputs
and never sees an expected answer. Expected answers are built at run time from a fresh random
seed, so they cannot be known in advance.

Every pull request to main changes the rules, and main() below decides whether it may land.
Exit status 0 means PASS. Any other status, including a crash, means FAIL.
"""
import argparse
import ast
import importlib.util
import io
import json
import os
import random
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile

MAX_FILE_BYTES = 256 * 1024
CHILD_TIMEOUT_S = 60
JOB_ID = re.compile(r"[A-Z][0-9]{3}")
FILE_NAME = re.compile(r"[a-z_][a-z0-9_]*\.py")


class GateError(Exception):
    """A reason to fail. The message is printed; nothing secret goes in it."""


# --------------------------------------------------------------------------- git

def git(repo, *args, binary=False):
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True)
    if r.returncode != 0:
        msg = r.stderr.decode("utf-8", "replace").strip()[:300]
        raise GateError(f"git {' '.join(args[:2])} failed: {msg}")
    return r.stdout if binary else r.stdout.decode("utf-8", "replace")


def exists_at(repo, ref, path):
    r = subprocess.run(["git", "-C", repo, "cat-file", "-e", f"{ref}:{path}"],
                       capture_output=True)
    return r.returncode == 0


def extract(repo, ref, paths, dest):
    """Write exactly what is committed at ref under paths into dest. No links."""
    present = [p for p in paths if exists_at(repo, ref, p)]
    if not present:
        return
    data = git(repo, "archive", "--format=tar", ref, "--", *present, binary=True)
    with tarfile.open(fileobj=io.BytesIO(data)) as tf:
        for m in tf.getmembers():
            if not (m.isfile() or m.isdir()):
                raise GateError(f"{m.name}: links and special files are not allowed")
        tf.extractall(dest, filter="data")


def changed_paths(repo, base, head):
    out = git(repo, "diff", "--name-status", "--no-renames", "-z", base, head)
    parts = [p for p in out.split("\0") if p != ""]
    if len(parts) % 2:
        raise GateError("could not read the list of changed files")
    return [(parts[i], parts[i + 1]) for i in range(0, len(parts), 2)]


# --------------------------------------------------------------------------- jobs

def read_queue(jobs_dir):
    path = os.path.join(jobs_dir, "QUEUE")
    if not os.path.isfile(path):
        raise GateError("jobs/QUEUE is missing")
    ids = []
    with open(path, encoding="utf-8") as f:
        for raw in f:
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            if not JOB_ID.fullmatch(line):
                raise GateError(f"jobs/QUEUE: '{line}' is not a job id like J001")
            if line in ids:
                raise GateError(f"jobs/QUEUE: {line} is listed twice")
            ids.append(line)
    return ids


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_job(jobs_dir, jid):
    if jobs_dir not in sys.path:
        sys.path.insert(0, jobs_dir)  # jobs/ may hold helpers shared by cases.py and checks.py
    d = os.path.join(jobs_dir, jid)
    for need in ("job.json", "JOB.md", "cases.py"):
        if not os.path.isfile(os.path.join(d, need)):
            raise GateError(f"jobs/{jid}/{need} is missing")
    with open(os.path.join(d, "job.json"), encoding="utf-8") as f:
        spec = json.load(f)
    if spec.get("id") != jid:
        raise GateError(f"jobs/{jid}/job.json: id must be {jid}")
    files = spec.get("files")
    if not isinstance(files, list) or not files or not all(
            isinstance(x, str) and FILE_NAME.fullmatch(x) for x in files):
        raise GateError(f"jobs/{jid}/job.json: files must list plain .py names")
    if not isinstance(spec.get("min_cases"), int) or spec["min_cases"] < 1:
        raise GateError(f"jobs/{jid}/job.json: min_cases must be a positive integer")
    cases_mod = load_module(os.path.join(d, "cases.py"), f"yard_cases_{jid}")
    checks_path = os.path.join(d, "checks.py")
    checks_mod = load_module(checks_path, f"yard_checks_{jid}") if os.path.isfile(checks_path) else None
    return spec, cases_mod, checks_mod


def make_cases(jid, spec, cases_mod, seed):
    try:
        cases = cases_mod.cases(random.Random(seed))
    except Exception as e:
        raise GateError(f"jobs/{jid}/cases.py failed to build cases: {type(e).__name__}")
    if not isinstance(cases, list) or len(cases) < spec["min_cases"]:
        raise GateError(f"jobs/{jid}: fewer than {spec['min_cases']} cases")
    names = set()
    for c in cases:
        ok = (isinstance(c, dict) and isinstance(c.get("name"), str) and isinstance(c.get("req"), str)
              and isinstance(c.get("call"), dict) and isinstance(c["call"].get("module"), str)
              and isinstance(c["call"].get("function"), str)
              and isinstance(c["call"].get("args", []), list)
              and isinstance(c["call"].get("kwargs", {}), dict)
              and (("expect" in c) != ("raises" in c)))
        if not ok:
            raise GateError(f"jobs/{jid}/cases.py: a case is malformed")
        if c["name"] in names:
            raise GateError(f"jobs/{jid}/cases.py: case name {c['name']} is repeated")
        names.add(c["name"])
        try:
            json.dumps([c["call"], c.get("expect")])
        except (TypeError, ValueError):
            raise GateError(f"jobs/{jid}/cases.py: case {c['name']} is not plain JSON")
    return cases


# --------------------------------------------------------------------------- child

CHILD = r'''
import importlib, json, os, sys
def canon(v):
    return json.loads(json.dumps(v, sort_keys=True))
def names(e):
    return [k.__module__ + "." + k.__qualname__ for k in type(e).__mro__]
def main():
    req = json.loads(sys.stdin.read())
    sys.stdin.close()
    sys.path.insert(0, os.getcwd())
    mods, out = {}, []
    for c in req["calls"]:
        try:
            m = c["module"]
            if m not in mods:
                mods[m] = importlib.import_module(m)
            v = getattr(mods[m], c["function"])(*c.get("args", []), **c.get("kwargs", {}))
        except BaseException as e:
            out.append({"ok": False, "raises": names(e)})
            continue
        try:
            out.append({"ok": True, "value": canon(v)})
        except BaseException:
            out.append({"ok": True, "value": {"__not_json__": type(v).__name__}})
    sys.stdout.write("\nYARD-RESULTS " + json.dumps(out) + "\n")
    sys.stdout.flush()
main()
'''


def run_child(soldir, calls, prefix, python, timeout):
    env = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": "/nonexistent",
           "PYTHONDONTWRITEBYTECODE": "1"}
    cmd = [*prefix, python, "-I", "-c", CHILD]
    try:
        p = subprocess.run(cmd, input=json.dumps({"calls": calls}).encode(), cwd=soldir,
                           env=env, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, f"the solution did not finish within {timeout} s"
    text = p.stdout[-8_000_000:].decode("utf-8", "replace")
    line = None
    for row in text.splitlines():
        if row.startswith("YARD-RESULTS "):
            line = row
    if line is None:
        return None, "the solution's process ended without reporting results"
    try:
        results = json.loads(line[len("YARD-RESULTS "):])
    except ValueError:
        return None, "the solution's process reported unreadable results"
    if not isinstance(results, list) or len(results) != len(calls):
        return None, "the solution's process reported the wrong number of results"
    return results, None


def judge(case, got):
    """True only if the solution's own output matches what the case expects."""
    if not isinstance(got, dict):
        return False, "no result"
    if "raises" in case:
        want = case["raises"] if "." in case["raises"] else "builtins." + case["raises"]
        raised = got.get("raises")
        if got.get("ok") is False and isinstance(raised, list) and want in raised:
            return True, ""
        if got.get("ok") is True:
            return False, "returned a value where the job requires an error"
        return False, f"raised {short(raised)}, not the error the job requires"
    if got.get("ok") is not True:
        return False, f"raised {short(got.get('raises'))}"
    if json.dumps(got.get("value"), sort_keys=True) == json.dumps(case["expect"], sort_keys=True):
        return True, ""
    return False, "wrong result"


def short(raised):
    if isinstance(raised, list) and raised and isinstance(raised[0], str):
        return raised[0].replace("builtins.", "")
    return "an unknown error"


# --------------------------------------------------------------------------- checks

def run_job(jid, spec, cases_mod, checks_mod, texts, seed, prefix, python, timeout, report):
    fails = []
    if checks_mod is not None:
        try:
            for msg in checks_mod.check(dict(texts)):
                fails.append(f"rule: {msg}")
        except Exception as e:
            raise GateError(f"jobs/{jid}/checks.py failed: {type(e).__name__}")
    cases = make_cases(jid, spec, cases_mod, seed)
    soldir = tempfile.mkdtemp(prefix="yard-sol-")
    try:
        os.chmod(soldir, 0o755)
        for name, text in texts.items():
            with open(os.path.join(soldir, name), "w", encoding="utf-8") as f:
                f.write(text)
            os.chmod(os.path.join(soldir, name), 0o644)
        results, problem = run_child(soldir, [c["call"] for c in cases], prefix, python, timeout)
    finally:
        shutil.rmtree(soldir, ignore_errors=True)
    passed = 0
    if problem:
        fails.append(f"all {len(cases)} cases: {problem}")
    else:
        for case, got in zip(cases, results):
            ok, why = judge(case, got)
            if ok:
                passed += 1
            else:
                fails.append(f"case {case['name']} (requirement {case['req']}): {why}")
    report.append(f"{jid}: {passed}/{len(cases)} cases passed")
    return fails


# --------------------------------------------------------------------------- commits

def read_json_stream(path):
    """gh api --paginate writes one JSON value per page; accept any number of them."""
    text = open(path, encoding="utf-8").read()
    dec, i, out = json.JSONDecoder(), 0, []
    while True:
        while i < len(text) and text[i].isspace():
            i += 1
        if i >= len(text):
            break
        value, i = dec.raw_decode(text, i)
        out.extend(value if isinstance(value, list) else [value])
    return out


def check_commits(path, worker):
    """Every commit in a pull request that changes the rules must be verified by GitHub
    and must not come from the worker's account."""
    if not path or not os.path.isfile(path):
        raise GateError("the pull request's commit list was not provided")
    commits = read_json_stream(path)
    if not commits:
        raise GateError("the pull request has no commits listed")
    for c in commits:
        sha = str(c.get("sha", "?"))[:10]
        verified = (((c.get("commit") or {}).get("verification") or {}).get("verified")
                    if "commit" in c else c.get("verified"))
        author = (c.get("author") or {}).get("login") if isinstance(c.get("author"), dict) else c.get("author")
        committer = (c.get("committer") or {}).get("login") if isinstance(c.get("committer"), dict) else c.get("committer")
        if verified is not True:
            raise GateError(f"commit {sha} is not verified by GitHub")
        if worker in (author, committer):
            raise GateError(f"commit {sha} comes from the worker's account")


# --------------------------------------------------------------------------- main

def validate_texts(jid, spec, texts):
    """The submitted files must be exactly the job's files: plain UTF-8 Python, small, parseable."""
    want = sorted(spec["files"])
    if sorted(texts) != want:
        raise GateError(f"the submission must hold exactly {', '.join(want)}; it holds {', '.join(sorted(texts)) or 'nothing'}")
    for name, text in texts.items():
        if len(text.encode("utf-8")) > MAX_FILE_BYTES:
            raise GateError(f"{name} is larger than {MAX_FILE_BYTES} bytes")
        try:
            ast.parse(text, filename=name)
        except SyntaxError as e:
            raise GateError(f"{name} is not valid Python (line {e.lineno})")


def main(argv=None):
    """The pull-request gate. Every pull request to main is a change to the rules: jobs, tests,
    gate code, workflows or settings. Work is never submitted by pull request; see judge_issue.py."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--head", default="HEAD", help="the pull request's merge commit")
    ap.add_argument("--base", default=None, help="testing only; normally the merge commit's first parent")
    ap.add_argument("--author", required=True, help="login of the pull request's author")
    ap.add_argument("--head-sha", default=None, help="the pull request's head commit, from the event")
    ap.add_argument("--head-repo", required=True)
    ap.add_argument("--repo-name", required=True)
    ap.add_argument("--commits", default=None, help="file with the pull request's commits (gh api)")
    ap.add_argument("--tmp", required=True)
    ap.add_argument("--seed", type=int, default=None, help="testing only")
    a = ap.parse_args(argv)

    seed = a.seed if a.seed is not None else int.from_bytes(os.urandom(8), "big")
    report, fails = [f"seed {seed}", "kind: change to the rules"], []
    try:
        head = git(a.repo, "rev-parse", a.head).strip()
        if a.base is None:
            parents = git(a.repo, "rev-list", "--parents", "-n", "1", head).split()[1:]
            if len(parents) != 2:
                raise GateError("expected the pull request's merge commit (two parents)")
            base, pr_head = parents
            if a.head_sha and pr_head != a.head_sha:
                raise GateError("the merge commit does not contain the pull request's head")
        else:
            base = git(a.repo, "rev-parse", a.base).strip()
        trusted = os.path.join(a.tmp, "trusted")
        proposed = os.path.join(a.tmp, "proposed")
        for d in (trusted, proposed):
            shutil.rmtree(d, ignore_errors=True)
            os.makedirs(d)
            os.chmod(d, 0o700)
        extract(a.repo, base, ["gate"], trusted)
        with open(os.path.join(trusted, "gate", "config.json"), encoding="utf-8") as f:
            worker = json.load(f)["worker"]
        if a.author == worker:
            raise GateError("the worker's account may not change the gate, the jobs, the workflows or the settings")
        if a.head_repo != a.repo_name:
            raise GateError("changes to the rules must come from a branch of this repository, not a fork")
        check_commits(a.commits, worker)
        report.append(f"{len(changed_paths(a.repo, base, head))} files changed")
        extract(a.repo, head, ["gate", "jobs"], proposed)
        with open(os.path.join(proposed, "gate", "config.json"), encoding="utf-8") as f:
            if not json.load(f).get("worker"):
                raise GateError("gate/config.json must name the worker")
        for jid in read_queue(os.path.join(proposed, "jobs")):
            spec, cases_mod, _ = load_job(os.path.join(proposed, "jobs"), jid)
            n = len(make_cases(jid, spec, cases_mod, seed))
            report.append(f"{jid}: definition loads, {n} cases built")
    except GateError as e:
        fails.append(str(e))
    except Exception as e:  # anything unexpected fails closed
        fails.append(f"gate error: {type(e).__name__}: {str(e)[:200]}")

    verdict = "PASS" if not fails else "FAIL"
    print("\n".join([f"GATE {verdict}"] + report + fails))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(f"## Gate: {verdict}\n\n" + "\n".join(f"- {x}" for x in report + fails) + "\n")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
