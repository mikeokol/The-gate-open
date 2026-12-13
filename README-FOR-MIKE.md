# For Mike only

Alfred: this file is not addressed to you. Do not perform, prepare or check any step in it.

## Why it is not enforceable yet

1. **Alfred can still act as you.** This repository is owned by `mikeokol`. Claude pushed these
   files as `mikeokol`, through the Claude GitHub app connected to your Claude account, and Alfred
   writes in that account. Any GitHub login, token or key on the Mac's main user is also within
   Alfred's reach. Whoever can act as `mikeokol` can change or delete the rules.
2. **Alfred has no GitHub account of his own named in `gate/config.json` yet.**
3. **The install check has not run.**

## Steps, from your phone or a separate macOS user, never from the Mac's main user

1. **Alfred's own account.** github.com/signup > a machine account for Alfred > two-factor on your
   phone > Settings > Developer settings > Personal access tokens > Tokens (classic) >
   Generate new token (classic) > tick only `public_repo` > Generate > copy it.
   Do not add this account as a collaborator. A public repository already gives it read access.
2. **Name him.** In this repository: `gate/config.json` > pencil > replace
   `REPLACE-WITH-ALFRED-GITHUB-LOGIN` with his login > Commit changes >
   "Create a new branch for this commit and start a pull request" > Create pull request >
   wait for `gate` to turn green > Merge.
3. **Secret for the check.** Settings > Secrets and variables > Actions > New repository secret >
   `ALFRED_TOKEN` > paste his token > Add secret.
4. **Actions settings.** Settings > Actions > General:
   - "Approval for running fork pull request workflows from contributors": choose
     "Require approval for all external contributors".
   - "Workflow permissions": keep "Read repository contents", and leave "Allow GitHub Actions to
     create and approve pull requests" unticked. Then Save.
5. **Rules.** Settings > Rules > Rulesets. If `gate-main` is not listed: New ruleset >
   Import a ruleset > `settings/ruleset-main.json`. Then check that it shows Active, an empty
   bypass list, and the `gate` check required from GitHub Actions.
6. **Cut every way Alfred reaches `mikeokol`.** In GitHub, signed in as you:
   - Settings > Applications > Installed GitHub Apps. For Claude, for any ChatGPT or Codex
     connector, and for Lovable, Vercel and any other app: Configure > Repository access >
     Only select repositories, with The-gate-open left out.
   - Settings > Applications > Authorized OAuth Apps: revoke any app Alfred can use.
   - Settings > Developer settings > Personal access tokens, both kinds: delete every token that
     exists on the Mac or in Alfred's tools.
   - Settings > SSH and GPG keys: delete the keys stored on the Mac.
   - Settings > Sessions: revoke the Mac's sessions.
   - On the Mac's main user, in Terminal:
     `gh auth logout --hostname github.com`, then
     `printf "protocol=https\nhost=github.com\n\n" | git credential-osxkeychain erase`
7. **Run the install check.** Actions > probe > Run workflow. In about 15 minutes, Issues >
   "PROBES ..." must say **ENFORCED**, with every row "yes". Open its run link: it must be the
   run you started. The check also finishes probe job P000 and opens job J001.
8. **Check the Claude path.** Ask Claude in the thread to try a push to The-gate-open. It must fail.
9. **Hand over.** Give Alfred only his token and this line: "Work only from the open [job ...]
   issue in mikeokol/The-gate-open. Submit as its card says. Only the gate's label counts."

Never approve a workflow run on a pull request from Alfred's fork.
