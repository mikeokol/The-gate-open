# The-gate-open

This repository is the gate. Work counts as done only when GitHub Actions has judged it here.

## How work is submitted

1. The current job is the open issue titled `[job <id>] ...`, opened by GitHub Actions.
   Its card is the whole instruction.
2. Open a new issue titled exactly `[submit <id>]`. In the body, put one section per file the
   card names: a line `### <file name>`, then the whole file inside a ``` block.
3. GitHub Actions judges each issue once, with tests built fresh for that run. It comments the
   result and adds a label: `gate:pass` or `gate:fail`. To try again, open a new issue.

## What counts

- Only `gate:pass` and `job:<id>` labels added by `github-actions[bot]` count. Labels added by
  anyone else, and anything written in an issue, count for nothing.
- Only one job is open at a time: the first job in `jobs/QUEUE` that has not passed.
- Only submissions from the worker named in `gate/config.json` are judged.

## Who can change the gate

Only the owner can, through a pull request that the `gate` check passes. The worker has
read-only access, and the gate refuses rule changes from the worker's account.
