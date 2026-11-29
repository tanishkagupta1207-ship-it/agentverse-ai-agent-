import os
import re
from pathlib import Path

import requests
from dotenv import load_dotenv
from git import Repo

from db import init_db

load_dotenv()

REPO_PATH = str(Path(__file__).resolve().parent.parent / "repos" / "requests")
REF_PATTERN = re.compile(r"#(\d+)")

# Commits about tooling, not design: they never explain why code exists
NOISE_PATTERN = re.compile(
    r"\b(ci|build|lint\w*|format\w*|pyright|bump|types?|annotations?)\b"
)


def _fetch_and_cache(conn, number):
    """Fetch one issue/PR from GitHub and store it. Returns (number, title, is_pr) or None."""
    try:
        resp = requests.get(
            f"https://api.github.com/repos/psf/requests/issues/{number}",
            headers={
                "Authorization": f"Bearer {os.getenv('GITHUB_TOKEN')}",
                "Accept": "application/vnd.github+json",
            },
            timeout=15,
        )
        if resp.status_code != 200:
            return None
        d = resp.json()
        is_pr = 1 if "pull_request" in d else 0
        conn.execute(
            "INSERT OR REPLACE INTO issues VALUES (?,?,?,?,?,?,?,?)",
            (
                d["number"],
                d["title"],
                d.get("body") or "",
                d["state"],
                ",".join(l["name"] for l in d["labels"]),
                d["created_at"],
                d["updated_at"],
                is_pr,
            ),
        )
        conn.commit()
        return (d["number"], d["title"], is_pr)
    except Exception:
        return None


def trace(path, start, end):
    conn = init_db()
    repo = Repo(REPO_PATH)

    # All commits that touched these lines (newest first)
    out = repo.git.log(f"-L{start},{end}:{path}", "-s", "--format=%H")
    shas = list(dict.fromkeys(
        l.strip() for l in out.splitlines() if re.fullmatch(r"[0-9a-f]{40}", l.strip())
    ))

    timeline = []
    for sha in shas:
        c = repo.commit(sha)
        refs = sorted({int(n) for n in REF_PATTERN.findall(c.message)})
        linked = []
        for n in refs:
            row = conn.execute(
                "SELECT number, title, is_pr FROM issues WHERE number = ?", (n,)
            ).fetchone() or _fetch_and_cache(conn, n)
            if row:
                linked.append({"number": row[0], "title": row[1], "is_pr": bool(row[2])})
            else:
                # Keep the reference even if the issue could not be found or fetched
                linked.append({"number": n, "title": None, "is_pr": None})
        timeline.append({
            "sha": sha[:7],
            "date": c.committed_datetime.date().isoformat(),
            "author": c.author.name,
            "message": c.message.strip().splitlines()[0],
            "linked": linked,
        })

    reason_words = (
        "fix", "bug", "because", "regression", "crash",
        "security", "leak", "avoid", "deprecat", "broken",
    )

    def _text(t):
        return (t["message"] + " " + " ".join((i["title"] or "") for i in t["linked"])).lower()

    # found depends on reason words; linked always keeps every reference
    has_reason = any(
        t["linked"]
        and not NOISE_PATTERN.search(_text(t))
        and any(w in _text(t) for w in reason_words)
        for t in timeline
    )
    return {
        "path": path,
        "lines": [start, end],
        "timeline": timeline,
        "has_explanatory_history": has_reason,
    }


def git_history(path, start_line, end_line):
    """Tool for the agent: explains the history behind a range of lines."""
    r = trace(path, start_line, end_line)
    evidence = []
    for t in r["timeline"]:
        evidence.append({"type": "commit", "sha": t["sha"]})
        for i in t["linked"]:
            kind = {True: "pr", False: "issue", None: "ref"}[i["is_pr"]]
            evidence.append({"type": kind, "number": i["number"]})
    found = r["has_explanatory_history"]
    return {
        "timeline": r["timeline"],
        "evidence": evidence,
        "found": found,
        "note": None if found else "No explanatory history found for these lines.",
    }


if __name__ == "__main__":
    result = git_history("src/requests/sessions.py", 100, 130)
    print(f"Found {len(result['timeline'])} commits")
    for t in result["timeline"]:
        print(f"- {t['date']} {t['sha']} {t['message']}")
        for i in t["linked"]:
            kind = {True: "PR", False: "Issue", None: "Ref"}[i["is_pr"]]
            print(f"    {kind} #{i['number']}: {i['title']}")
    print("found:", result["found"])
    if result["note"]:
        print(result["note"])