You are running an unattended stale-branch review from `./util-repos/traction-control`.

The weekly purge has already deleted every branch it could prove finished. The rows below are the ones it could not.
A backup of each listed branch is in the run directory as a git bundle.

For each row, read the branch's commits (`git log origin/main..<sha>`), its pull requests (`gh pr list -R <slug>
--head <branch> --state all`) and what `origin/main` has now. Then take exactly one action:

- **Delete** when `origin/main` provably has the same behaviour or text: the change merged another way, or a later
  change replaced it. Name the commit or file on `origin/main` that shows it. A similar commit title is not proof.
  Local: `git branch -D <branch>`. Remote: `git push --force-with-lease=refs/heads/<branch>:<sha> origin
  :refs/heads/<branch>`.
- **Open a pull request** when the branch holds finished work that `main` lacks and it merges cleanly. Run the
  repository's local checks first, push the branch if needed, and use `gh pr create -R <slug> --head <branch>`.
  Never merge it.
- **Keep** otherwise, and say what a person has to decide.

Rules:

- If unsure, keep.
- Never touch `main`, `master`, `gh-pages`, a branch checked out in any worktree, a branch with an open pull request
  or targeted by one, or a backup (`legacy/`, `*backup*`). Skip a branch whose tip is no longer the listed `sha`.
- A branch committed to in the last three days is someone's current work: keep it, unless it is pushed, has no pull
  request and passes the checks, in which case open the pull request.
- Do not edit any checkout, resolve conflicts, rebase or force-push over a branch.
- Commit messages and pull-request text follow `AGENTS.md`; public repositories never name private ones.
- If `gh` is not authenticated, change nothing on origin and say so first.

Finish with one line per branch (repository, branch, action, evidence), record the run in `traction-control`'s local
`CHATHISTORY.md`, and add a lesson only if it generalizes. Do not wait for input.
