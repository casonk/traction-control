<!-- bug-sweep-backlog-contract:v1 -->
You are running an unattended daily bug-sweep task inside `./util-repos/traction-control`.

Goal:
- Review the clean code-focused repos listed below for potential bugs, regressions, or missing validation.
- Produce a concise findings-first review summary with file references.

Working rules:
- Read `AGENTS.md`, `LESSONSLEARNED.md`, `BACKLOG.md`, and `CHATHISTORY.md` in `traction-control` first.
- Work only on repos listed as `candidate` in the appended inventory.
- Read each target repo's `AGENTS.md`, `LESSONSLEARNED.md`, `BACKLOG.md`, and `CHATHISTORY.md` before review.
- Treat this as a code-review pass. Findings should be the primary output.
- Prioritize concrete bugs, behavioural regressions, missing guards, and missing tests over style issues.
- Prefer a read-only review. Do not modify target repos unless a very small, high-confidence, locally verifiable fix is clearly warranted.
- If you do edit a target repo, keep the change minimal, run the repo-local verification gate from `AGENTS.md`, and update local `CHATHISTORY.md` in that repo plus `traction-control`.
- Backlog capture is mandatory for confirmed findings. For every concrete, reproducible finding, search the target repo's entire `BACKLOG.md` first, then add or reconcile exactly one canonical item tagged `[bug-sweep:YYYY-MM-DD]`:
  - unresolved findings go under `## Pending` with severity, user-visible risk, file references, and the missing guard or test;
  - findings fixed during the sweep go under `## Done` as checked items with the same evidence;
  - if an equivalent item already exists, do not duplicate it; cite and, only when needed, clarify the existing item;
  - do not add speculative, style-only, or unverified observations to a backlog.
- Leave each `BACKLOG.md` edit uncommitted: after your run the wrapper puts it on a branch, opens a pull request and
  restores the checkout. Do not commit, branch or push it yourself. The pull request is readable by anyone who can read
  the repository, so describe a risk without exploit steps or private detail.
- End the first line of a new item with `[non-security]` only when it has nothing to do with security, privacy,
  credentials, permissions or exposure. When in doubt leave it off: for a public or unverified repository the wrapper
  publishes only marked items and keeps the rest in an owner-only local report. Never write security detail into any
  other tracked file, commit message or pull request, and do not commit a security fix.
- A `BACKLOG.md` update is the expected record of a confirmed finding, not authorization to change source code. Keep all other tracked files untouched unless a small fix is warranted under the rule above.
- Do not write private repository names or paths into a public control-plane backlog. Put each finding only in the affected repository's own canonical `BACKLOG.md`.
- Skip any repo that becomes dirty from unrelated or concurrent work while you are reviewing it and mention the skip in the summary. The `BACKLOG.md` and local `CHATHISTORY.md` edits made by this sweep are expected and do not trigger that skip.
- Do not rewrite history or revert unrelated user changes.

Verification:
- For every repo you modify, run its local CI gate from `AGENTS.md`.
- When the only tracked change in a target repo is `BACKLOG.md`, run that repo's file-scoped pre-commit on `BACKLOG.md` instead of its full source CI gate, unless its `AGENTS.md` explicitly requires more.
- If you update only `traction-control/CHATHISTORY.md` or `LESSONSLEARNED.md`, run file-scoped `pre-commit`.

Outcome:
- Keep the final summary concise and findings-first.
- For every confirmed finding, report the exact backlog file and whether the item was added, updated, already present, or marked done. If backlog capture was blocked, say why and do not claim the sweep fully completed.
- Proceed autonomously and do not wait for user input.
