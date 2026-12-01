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
assert r["created"] is False, r
print("Test 2 passed: token is single-use")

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

print("All approval tests passed")