import os
import tempfile

# Use a temporary database and a fake target repo
os.environ["ORACLE_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["TARGET_REPO"] = "test-user/test-repo"

import approval
from db import init_db

approval._post_issue = lambda repo, title, body: "https://example.com/issue/1"  # fake GitHub


def new_proposal():
    return approval.propose_issue("Title", "Body", ["src/a.py:1-5"])["proposal_id"]


# Test 1: editing after approval makes the token invalid
pid = new_proposal()
tok = approval.issue_approval_token(pid, "s1")
approval.edit_proposal(pid, "Changed title", "Body", ["src/a.py:1-5"])
r = approval.create_issue(pid, tok, "s1")
assert r["created"] is False and "content changed" in r["reason"], r
print("Test 1 passed: edited content invalidates the token")

# Test 2: a token cannot be used twice
pid = new_proposal()
tok = approval.issue_approval_token(pid, "s1")
assert approval.create_issue(pid, tok, "s1")["created"] is True
r = approval.create_issue(pid, tok, "s1")

print("Test 2 passed: token is single-use")
assert r["created"] is False, r
# Test 3: an expired token fails
pid = new_proposal()
tok = approval.issue_approval_token(pid, "s1")
conn = init_db()
conn.execute("UPDATE approval_tokens SET expires_at='2000-01-01T00:00:00+00:00'")
conn.commit()
r = approval.create_issue(pid, tok, "s1")
assert r["created"] is False and "expired" in r["reason"], r
print("Test 3 passed: expired token is rejected")

# Test 4: missing and wrong tokens are rejected
pid = new_proposal()
for bad in (None, "wrong-token"):
    r = approval.create_issue(pid, bad, "s1")
    assert r["created"] is False and "invalid token" in r["reason"], r
print("Test 4 passed: missing and wrong tokens are rejected")

# Test 5: a rejected proposal cannot be approved or created
pid = new_proposal()
tok = approval.issue_approval_token(pid, "s1")
assert approval.reject_proposal(pid, "s1")["rejected"] is True
assert approval.issue_approval_token(pid, "s1") is None
r = approval.create_issue(pid, tok, "s1")
assert r["created"] is False and "rejected" in r["reason"], r
print("Test 5 passed: rejected proposal cannot be used")

# Test 6: unknown proposal
r = approval.create_issue("doesnotexist", "x", "s1")
assert r["created"] is False and "unknown proposal" in r["reason"], r

# Test 7: token used from another session
pid = new_proposal()
tok = approval.issue_approval_token(pid, "s1")
r = approval.create_issue(pid, tok, "s2")
assert r["created"] is False and "another session" in r["reason"], r

# Test 8: token issued for a different proposal
pid_a, pid_b = new_proposal(), new_proposal()
tok_a = approval.issue_approval_token(pid_a, "s1")
r = approval.create_issue(pid_b, tok_a, "s1")
assert r["created"] is False and "another proposal" in r["reason"], r

# Test 9: unsafe target repo
pid = new_proposal()
tok = approval.issue_approval_token(pid, "s1")
for bad in ("psf/requests", ""):
    os.environ["TARGET_REPO"] = bad
    r = approval.create_issue(pid, tok, "s1")
    assert r["created"] is False and "TARGET_REPO" in r["reason"], r
os.environ["TARGET_REPO"] = "test-user/test-repo"
print("Tests 6-9 passed")

# Test 10: get_proposal returns the preview and never any token
pid = new_proposal()
g = approval.get_proposal(pid)
assert g["title"] == "Title" and g["body"] == "Body" and g["citations"] == ["src/a.py:1-5"], g
assert g["status"] == "pending" and not any("token" in k for k in g), g
assert approval.get_proposal("does-not-exist") is None
print("Test 10 passed: get_proposal is read-only")

# Test 11: a tampered stored hash is rejected even with a valid token
pid = new_proposal()
tok = approval.issue_approval_token(pid, "s1")
conn = init_db()
conn.execute("UPDATE proposals SET content_hash='tampered' WHERE id=?", (pid,))
conn.commit()
r = approval.create_issue(pid, tok, "s1")
assert r["created"] is False and "stored hash" in r["reason"], r
print("Test 11 passed: stored hash mismatch is rejected")

print("All approval tests passed")