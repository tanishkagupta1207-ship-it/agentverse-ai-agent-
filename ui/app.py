import json
import os
import sys
import uuid
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
for p in (ROOT, ROOT / "data_layer"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import subprocess
_REQ = ROOT / "repos" / "requests"
if not (_REQ / ".git").exists():
    _REQ.parent.mkdir(exist_ok=True)
    subprocess.run(["git", "clone", "https://github.com/psf/requests.git", str(_REQ)], check=True)
    subprocess.run(["git", "-C", str(_REQ), "checkout", "3c7baaa"], check=True)

from agent.agent_loop import run_agent
import approval

st.set_page_config(page_title="Oracle Onboard", layout="wide")
st.title("Oracle Onboard")
st.subheader("Evidence-backed repository assistant")
st.write("Ask questions about the indexed repository.")

if "session_id" not in st.session_state:
    st.session_state.session_id = str(uuid.uuid4())
if "history" not in st.session_state:
    st.session_state.history = []
if "outcomes" not in st.session_state:
    st.session_state.outcomes = {}


def find_proposal_ids(tool_trace):
    ids = []
    for entry in tool_trace or []:
        if not isinstance(entry, dict):
            continue
        pid = entry.get("proposal_id")
        if not pid:
            for key in ("result", "output", "preview"):
                v = entry.get(key)
                if isinstance(v, dict) and v.get("proposal_id"):
                    pid = v["proposal_id"]
        if pid and pid not in ids:
            ids.append(pid)
    return ids


def render_proposal(pid, key):
    p = approval.get_proposal(pid)
    if p is None:
        st.error("Proposal not found.")
        return
    sid = st.session_state.session_id
    with st.container(border=True):
        st.markdown("**Draft GitHub issue - waiting for your approval**")
        st.markdown(f"**{p['title']}**")
        st.write(p["body"])
        if p["citations"]:
            st.caption("Citations: " + ", ".join(p["citations"]))
        st.caption(f"Status: {p['status']}")

        outcome = st.session_state.outcomes.get(pid)
        if outcome:
            kind, msg = outcome
            {"success": st.success, "error": st.error}.get(kind, st.info)(msg)

        if p["status"] == "pending":
            c1, c2 = st.columns(2)
            if c1.button("Approve", key=f"approve_{key}_{pid}"):
                token = approval.issue_approval_token(pid, sid)
                if token is None:
                    st.session_state.outcomes[pid] = (
                        "error", "Could not issue approval (proposal is not pending).")
                else:
                    r = approval.create_issue(pid, token, sid)
                    if r.get("created"):
                        st.session_state.outcomes[pid] = (
                            "success", f"Issue created: {r.get('url')}")
                    else:
                        st.session_state.outcomes[pid] = (
                            "error", f"Not created: {r.get('reason')}")
                st.rerun()
            if c2.button("Reject", key=f"reject_{key}_{pid}"):
                r = approval.reject_proposal(pid, sid)
                if r.get("rejected"):
                    st.session_state.outcomes[pid] = ("info", "Proposal rejected. Nothing was sent to GitHub.")
                else:
                    st.session_state.outcomes[pid] = ("error", f"Not rejected: {r.get('reason')}")
                st.rerun()


def render_turn(i, turn):
    if turn["error"]:
        st.error(f"Something went wrong: {turn['error']}")
        return
    result = turn["result"]
    if result.not_found:
        st.warning(result.note or "Not found in this repository.")
    else:
        for claim in result.claims:
            st.markdown(f"**{claim.label.upper()}**")
            st.write(claim.text)
            if claim.note:
                st.caption(claim.note)
            for evidence in claim.evidence:
                st.caption(str(evidence))
    for pid in find_proposal_ids(turn["trace"]):
        render_proposal(pid, i)
    with st.expander("Tool trace"):
        st.code(json.dumps(turn["trace"], indent=2, default=str)[:6000])


question = st.chat_input("Ask a question about this repository...")
if question:
    with st.spinner("Analyzing your repository..."):
        try:
            result, downgrade_log, tool_trace = run_agent(question)
            st.session_state.history.append(
                {"question": question, "result": result, "trace": tool_trace, "error": None})
        except Exception as e:
            st.session_state.history.append(
                {"question": question, "result": None, "trace": [], "error": str(e)})

for i, turn in enumerate(st.session_state.history):
    st.chat_message("user").write(turn["question"])
    with st.chat_message("assistant"):
        render_turn(i, turn)
