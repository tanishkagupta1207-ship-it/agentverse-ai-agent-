# Data layer (Member B)

The data layer gives the agent the history and actions around the code: commits, issues, pull requests, repository sync, and approval-gated GitHub actions. It uses only git and the GitHub API, so it needs no OpenAI credits.

## What each file does

- `db.py`: SQLite database tables.
- `ingest_commits.py`: reads the latest 500 commits and stores #NNN references.
- `fetch_issues.py`, `fetch_open_issues.py`: fetch issues and PRs from GitHub.
- `why_trace.py`: shows the history behind a range of lines, with linked issues/PRs.
- `issue_tools.py`: `get_issue_or_pr` and `list_issues`.
- `sync.py`: re-indexes only changed, deleted or renamed `.py` files.
- `approval.py` and `mcp_server.py`: approval-gated GitHub issue creation.

## Why-trace

We run `git log -L` on a line range and keep every #NNN reference from the commit messages. `found` is true only if a non-tooling commit has a linked reference and a reason word (fix, bug, because, regression...). Otherwise the agent says no explanatory history was found.

## Approval-gated actions

- `propose_issue` only stores a draft. It never calls GitHub.
- Only the UI's Approve button creates a token.
- Tokens are random, single-use, expire in 10 minutes, and are tied to the content and session.
- If the content changes after approval, the token stops working.
- Every step is logged.

## Limitations

- Why-trace uses a keyword heuristic, so it can be wrong.
- Python repositories only; only `.py` files are synced.
- Only the latest 500 commits are ingested.
- Large repositories index slowly; GitHub rate limits apply.