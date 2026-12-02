import hashlib
import json
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import requests
from dotenv import load_dotenv

from db import init_db

load_dotenv()
TOKEN_TTL_MINUTES = 10


def _now():
    return datetime.now(timezone.utc)


def _content_hash(title, body, citations):
    payload = json.dumps(
        {"title": title, "body": body, "citations": citations}, sort_keys=True
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def _log(conn, proposal_id, event, detail=""):
    conn.execute(
        "INSERT INTO approval_log(proposal_id, event, detail, created_at) VALUES (?,?,?,?)",
        (proposal_id, event, detail, _now().isoformat()),
    )
    conn.commit()


def propose_issue(title, body, citations):
    """Tool for the agent: stores a proposal. Never calls GitHub."""
    conn = init_db()
    proposal_id = uuid.uuid4().hex[:12]
    chash = _content_hash(title, body, citations)
    conn.execute(
        "INSERT INTO proposals VALUES (?,?,?,?,?,?,?,?)",
        (proposal_id, title, body, json.dumps(citations), chash, "pending", None,
         _now().isoformat()),
    )
    conn.commit()
    _log(conn, proposal_id, "proposed", title)
    return {
        "proposal_id": proposal_id,
        "status": "pending",
        "preview": {"title": title, "body": body, "citations": citations},
    }


def edit_proposal(proposal_id, title, body, citations):
    """Changing the content changes the hash, so old tokens stop working."""
    conn = init_db()
    chash = _content_hash(title, body, citations)
    conn.execute(
        "UPDATE proposals SET title=?, body=?, citations=?, content_hash=? WHERE id=? AND status='pending'",
        (title, body, json.dumps(citations), chash, proposal_id),
    )
    conn.commit()
    _log(conn, proposal_id, "edited", title)


def issue_approval_token(proposal_id, session_id):
    """Called ONLY by the UI's Approve button. Never expose this to the model."""
    conn = init_db()
    row = conn.execute(
        "SELECT content_hash, status FROM proposals WHERE id=?", (proposal_id,)
    ).fetchone()
    if row is None or row[1] != "pending":
        _log(conn, proposal_id, "token_refused", "proposal missing or not pending")
        return None
    token = secrets.token_urlsafe(32)
    conn.execute(
        "INSERT INTO approval_tokens VALUES (?,?,?,?,?,0)",
        (
            hashlib.sha256(token.encode()).hexdigest(),  # only the hash is stored
            proposal_id,
            row[0],
            session_id,
            (_now() + timedelta(minutes=TOKEN_TTL_MINUTES)).isoformat(),
        ),
    )
    conn.commit()
    _log(conn, proposal_id, "approved", f"session={session_id}")
    return token


def reject_proposal(proposal_id, session_id="default"):
    """Called ONLY by the UI's Reject button. Never calls GitHub."""
    conn = init_db()
    cur = conn.execute(
        "UPDATE proposals SET status='rejected' WHERE id=? AND status='pending'",
        (proposal_id,),
    )
    conn.commit()
    if cur.rowcount != 1:
        _log(conn, proposal_id, "reject_refused", "proposal missing or not pending")
        return {"rejected": False, "reason": "proposal missing or not pending"}
    _log(conn, proposal_id, "user_rejected", f"session={session_id}")
    return {"rejected": True}


def get_proposal(proposal_id):
    """Read-only. Returns the proposal for the UI preview, or None. Never returns tokens."""
    conn = init_db()
    row = conn.execute(
        "SELECT id, title, body, citations, status FROM proposals WHERE id=?",
        (proposal_id,),
    ).fetchone()
    if row is None:
        return None
    return {"proposal_id": row[0], "title": row[1], "body": row[2],
            "citations": json.loads(row[3]), "status": row[4]}


def _post_issue(repo, title, body):
    resp = requests.post(
        f"https://api.github.com/repos/{repo}/issues",
        headers={
            "Authorization": f"Bearer {os.getenv('GITHUB_TOKEN')}",
            "Accept": "application/vnd.github+json",
        },
        json={"title": title, "body": body},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()["html_url"]


def create_issue(proposal_id, token, session_id="default"):
    """Creates the GitHub issue only if the token is valid, unused, unexpired,
    bound to this session, and the content has not changed."""
    conn = init_db()

    def reject(reason):
        _log(conn, proposal_id, "rejected", reason)
        return {"created": False, "reason": reason}

    repo = os.getenv("TARGET_REPO")
    if not repo or repo.lower() == "psf/requests":
        return reject("TARGET_REPO not set to a safe test repo")

    prop = conn.execute(
        "SELECT title, body, citations, content_hash, status FROM proposals WHERE id=?",
        (proposal_id,),
    ).fetchone()
    if prop is None:
        return reject("unknown proposal")
    title, body, citations_json, stored_hash, status = prop
    citations = json.loads(citations_json)
    if status != "pending":
        return reject(f"proposal status is {status}")

    current_hash = _content_hash(title, body, citations)
    if current_hash != stored_hash:
        return reject("stored hash mismatch")
    token_hash = hashlib.sha256((token or "").encode()).hexdigest()
    row = conn.execute(
        "SELECT proposal_id, content_hash, session_id, expires_at, used "
        "FROM approval_tokens WHERE token_hash=?",
        (token_hash,),
    ).fetchone()
    if row is None:
        return reject("invalid token")
    t_prop, t_hash, t_session, expires_at, used = row
    if t_prop != proposal_id:
        return reject("token belongs to another proposal")
    if t_session != session_id:
        return reject("token belongs to another session")
    if used:
        return reject("token already used")
    if datetime.fromisoformat(expires_at) < _now():
        return reject("token expired")
    if t_hash != current_hash:
        return reject("content changed after approval")

    # Mark as used BEFORE calling GitHub, so it can never be used twice
    cur = conn.execute(
        "UPDATE approval_tokens SET used=1 WHERE token_hash=? AND used=0", (token_hash,)
    )
    conn.commit()
    if cur.rowcount != 1:
        return reject("token already used")

    full_body = body + "\n\nCitations:\n" + "\n".join(f"- {c}" for c in citations)
    try:
        url = _post_issue(repo, title, full_body)
    except Exception as e:
        conn.execute("UPDATE proposals SET status='failed' WHERE id=?", (proposal_id,))
        conn.commit()
        _log(conn, proposal_id, "failed", str(e)[:200])
        return {"created": False, "reason": "GitHub call failed"}

    conn.execute(
        "UPDATE proposals SET status='created', result_url=? WHERE id=?", (url, proposal_id)
    )
    conn.commit()
    _log(conn, proposal_id, "created", url)
    return {"created": True, "url": url}