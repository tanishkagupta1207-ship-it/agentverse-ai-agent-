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

from agent.agent_loop import run_agent
from agent.brief import build_brief
from data_layer.sync import detect_changes, run_sync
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



def render_history_timeline(tool_trace):
    histories = [
        entry.get("output", {})
        for entry in (tool_trace or [])
        if entry.get("tool") == "git_history"
        and isinstance(entry.get("output"), dict)
    ]

    for history in histories:
        timeline = history.get("timeline", [])

        with st.expander("Why-history timeline", expanded=True):
            if not history.get("found"):
                st.info(history.get("note") or "No explanatory history found.")
            elif not timeline:
                st.info("No commits were found for this code range.")
            else:
                for item in timeline:
                    st.markdown(
                        f"**{item.get('date', 'Unknown date')} — "
                        f"{item.get('message', 'No commit message')}**"
                    )
                    st.caption(
                        f"Commit: {item.get('sha', 'N/A')} | "
                        f"Author: {item.get('author', 'Unknown')}"
                    )

                    for linked in item.get("linked", []):
                        kind = "PR" if linked.get("is_pr") else "Issue"
                        title = linked.get("title") or "Title unavailable"
                        st.write(
                            f"- {kind} #{linked.get('number')}: {title}"
                        )

                    st.divider()


def render_turn(i, turn):
    if turn["error"]:
        st.error(f"Something went wrong: {turn['error']}")
        return
    result = turn["result"]
    if result.not_found:
        st.warning(result.note or "Not found in this repository.")
    else:
        for claim in result.claims:
            with st.container(border=True):
                st.markdown(f"**{claim.label.upper()}**")
                st.write(claim.text)

                if claim.note:
                    st.caption(claim.note)

                for evidence in claim.evidence:
                    if evidence.type == "code":
                        url = (
                            "https://github.com/psf/requests/blob/"
                            "3c7baaa05ab4aa49cc819ce3a819d260de19c157/"
                            f"{evidence.path}#L{evidence.start}-L{evidence.end}"
                        )
                        st.markdown(
                            f"[View code: `{evidence.path}` "
                            f"(lines {evidence.start}-{evidence.end})]({url})"
                        )
                    elif evidence.type == "commit":
                        url = f"https://github.com/psf/requests/commit/{evidence.sha}"
                        st.markdown(f"[View commit: `{evidence.sha[:7]}`]({url})")
                    elif evidence.type == "issue":
                        url = f"https://github.com/psf/requests/issues/{evidence.number}"
                        st.markdown(f"[View issue #{evidence.number}]({url})")
                    elif evidence.type == "pr":
                        url = f"https://github.com/psf/requests/pull/{evidence.number}"
                        st.markdown(f"[View PR #{evidence.number}]({url})")
    render_history_timeline(turn["trace"])
    for pid in find_proposal_ids(turn["trace"]):
        render_proposal(pid, i)
    with st.expander("Tool trace"):
        st.code(json.dumps(turn["trace"], indent=2, default=str)[:6000])



st.divider()
st.divider()
st.header("Repository sync status")

try:
    sync_status = detect_changes()
    pending = sum(
        len(sync_status[key])
        for key in ("added", "modified", "deleted", "renamed")
    )

    if pending == 0:
        st.success("Repository is up to date.")
    else:
        st.warning(f"{pending} pending file changes detected.")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Added", len(sync_status["added"]))
    c2.metric("Modified", len(sync_status["modified"]))
    c3.metric("Deleted", len(sync_status["deleted"]))
    c4.metric("Renamed", len(sync_status["renamed"]))

    st.caption(f"Indexed commit: {(sync_status['base'] or 'None')[:7]}")
    st.caption(f"Current commit: {sync_status['head'][:7]}")

    if st.button("Sync repository", key="sync_repository"):
        with st.spinner("Updating repository index..."):
            sync_result = run_sync()
        st.success(sync_result["summary"])
except Exception as e:
    st.error(f"Could not check repository sync status: {e}")
st.header("Repository onboarding")
st.write("Get a guided introduction based on your experience level.")

level = st.selectbox(
    "Choose your experience level",
    ["beginner", "intermediate", "experienced"],
    format_func=str.title,
    key="onboarding_level",
)

if st.button("Generate onboarding brief", key="generate_brief"):
    with st.spinner("Preparing your repository onboarding brief..."):
        try:
            st.session_state.onboarding_brief = build_brief(
                level=level,
                n_issues=5,
                with_llm=True,
            )
            st.session_state.onboarding_error = None
        except Exception as e:
            st.session_state.onboarding_error = str(e)
            st.session_state.onboarding_brief = None

if st.session_state.get("onboarding_error"):
    st.error(f"Could not generate onboarding brief: {st.session_state.onboarding_error}")

brief = st.session_state.get("onboarding_brief")

if brief and brief.get("level") == level:
    st.subheader("Key modules")
    for item in brief.get("key_modules", []):
        with st.container(border=True):
            st.markdown(f"**{item.get('label', '').title()}**")
            st.write(item.get("text", ""))
            for evidence in item.get("evidence", []):
                st.caption(
                    f"{evidence.get('path', '')}:"
                    f"{evidence.get('start', '?')}-{evidence.get('end', '?')}"
                )

    st.subheader("Read these first")
    for item in brief.get("read_first", []):
        st.write(item.get("text", ""))
        for evidence in item.get("evidence", []):
            st.caption(
                f"{evidence.get('path', '')}:"
                f"{evidence.get('start', '?')}"
            )

    st.subheader("Architecture summary")
    architecture = brief.get("architecture") or {}
    if architecture.get("not_found"):
        st.info(architecture.get("note") or "Architecture summary unavailable.")
    else:
        for claim in architecture.get("claims", []):
            st.markdown(f"**{claim.get('label', '').title()}**")
            st.write(claim.get("text", ""))
            for evidence in claim.get("evidence", []):
                st.caption(str(evidence))

    st.subheader("Suggested first issues")
    for issue in brief.get("issues", []):
        with st.container(border=True):
            st.markdown(
                f"**#{issue['number']} — {issue['title']}**"
            )
            st.metric("Recommendation score", f"{issue['total']}/100")
            for factor, detail in issue.get("breakdown", {}).items():
                st.write(
                    f"**{factor.title()}**: {detail['score']}/100 "
                    f"(weight {detail['weight']})"
                )
                st.caption(detail.get("note", ""))
            st.caption("Evidence: GitHub issue #" + str(issue["number"]))

    if not brief.get("issues"):
        st.info("No suitable open issues were found for this experience level.")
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
# save-test
