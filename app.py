import html
import os
from pathlib import Path

import streamlit as st

st.set_page_config(page_title="Oracle Onboard", layout="wide")


# ============ BACKEND ============
def load_secrets():
    """Copy Streamlit Cloud secrets into environment variables."""
    try:
        for key, value in st.secrets.items():
            if isinstance(value, str):
                os.environ.setdefault(key, value)
    except Exception:
        pass  # no secrets file locally; .env is used instead


def get_answer(question: str):
    load_secrets()
    from agent.agent_loop import run_agent
    from agent.verifier import REPO_PATH

    try:
        result, log, trace = run_agent(question)
    except SystemExit as e:  # raised when the API key is missing
        return str(e), []

    labels = {"verified": "✅ Verified",
              "history_backed": "🕘 History-backed",
              "assumption": "⚠️ Assumption"}
    lines, evidence, seen = [], [], {}

    if result.not_found:
        lines.append(f"**Not found:** {result.note or 'No evidence in this repository.'}")
    elif result.note:
        lines.append(result.note)

    for claim in result.claims:
        refs = ""
        for item in claim.evidence:
            e = item.model_dump()
            if e["type"] == "code":
                name = f"{e['path']}:{e['start']}-{e['end']}"
                try:
                    source = (Path(REPO_PATH) / e["path"]).read_text(
                        encoding="utf-8", errors="replace").splitlines()
                    snippet = "\n".join(source[e["start"] - 1:e["end"]])
                except OSError:
                    snippet = "Source file is not available."
            elif e["type"] == "commit":
                name = f"commit {e['sha'][:10]}"
                snippet = e["sha"]
            else:
                name = f"{e['type']} #{e['number']}"
                snippet = name

            if name not in seen:
                evidence.append((name, snippet))
                seen[name] = len(evidence)
            refs += f" [{seen[name]}]"

        text = f"**{labels.get(claim.label, claim.label)}:** {claim.text}{refs}"
        if claim.note:
            text += f"  \n_{claim.note}_"
        lines.append(text)

    return "\n\n".join(lines) or "No answer returned.", evidence


# ============ DESIGN ============
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600&family=Geist+Mono:wght@400;500&display=swap');

.stApp {background:#f4f4f1; color:#111; font-family:'Geist',sans-serif;}
header[data-testid="stHeader"], footer {display:none;}
.block-container, [data-testid="stMainBlockContainer"] {max-width:100%; padding:0;}
[data-testid="stHorizontalBlock"] {gap:0;}

.st-key-left {min-height:100vh; padding:0 40px 32px;
  background:#f4f4f1 radial-gradient(#c9c9c3 1px, transparent 1px) 0 0/18px 18px;
  border-right:1px solid #111;}
.st-key-right {min-height:100vh; padding:32px 40px; background:#0c0c0c;}

.bar {display:flex; justify-content:space-between; margin:0 -40px; padding:20px 40px;
  border-bottom:1px solid #111; background:#f4f4f1; font:500 13px 'Geist Mono',monospace;}
.dim {display:flex; justify-content:space-between; color:#a3a39e; font:13px 'Geist Mono',monospace;}
.kicker {font:13px 'Geist Mono',monospace; margin-top:12vh;}
.hero {font:600 clamp(38px,4.6vw,68px)/1 'Geist',sans-serif; letter-spacing:-.04em; margin:24px 0;}
.sub {font-size:18px; line-height:1.6; color:#44443f; max-width:500px;}
.steps {display:grid; grid-template-columns:repeat(3,1fr); margin:12vh -40px -32px;
  border-top:1px solid #111; background:#f4f4f1;}
.steps div {padding:22px; font:13px 'Geist Mono',monospace; color:#55554f;}
.steps div + div {border-left:1px solid #111;}
.steps b {display:block; color:#111; font-weight:500; margin-bottom:6px;}
.asked {margin:24px 0 8px auto; width:fit-content; max-width:80%; background:#111; color:#fff;
  padding:16px 20px; font:14px 'Geist Mono',monospace;}

.stApp button {border-radius:0; font-family:'Geist Mono',monospace;}
.stApp button p {font-family:'Geist Mono',monospace; font-size:13px;}
.st-key-start button {background:#111; border:1px solid #111; color:#fff; padding:12px;}
.st-key-how button {background:#f4f4f1; border:1px solid #111; color:#111; padding:12px;}
.st-key-new button {background:transparent; border:1px solid #111; color:#111;}

.st-key-right p {color:#ededea; font-family:'Geist Mono',monospace; font-size:13px;}
.st-key-right [class*="st-key-ex"] button {background:#0c0c0c; border:1px solid #4a4a46;
  color:#ededea; justify-content:flex-start; padding:15px;}
.st-key-right [class*="st-key-ex"] button:hover {border-color:#fff;}
.st-key-right [data-testid="stExpander"] details {border:1px solid #3a3a37; border-radius:0;}
.st-key-right summary, .st-key-right summary p, .st-key-right summary svg {color:#fff; fill:#fff;}
.st-key-right summary:hover {background:#1c1c1c;}

[data-testid="stForm"] {border:1px solid #777; border-radius:0; padding:10px; margin-top:28px;}
[data-testid="stForm"] [data-baseweb="input"], [data-testid="stForm"] [data-baseweb="base-input"]
  {background:#fff; border:0; border-radius:0;}
[data-testid="stForm"] input {background:#fff; color:#111; font-family:'Geist Mono',monospace;}
[data-testid="stForm"] button {background:#ededea; color:#111; border:1px solid #111;}

.st-key-answer {background:#fff; border:1px solid #111; padding:24px;}
.st-key-answer p {color:#111; font-size:16px; line-height:1.6;}
</style>
""", unsafe_allow_html=True)

state = st.session_state
state.setdefault("history", [])
state.setdefault("pending", None)


def ask(q):
    state.pending = q


def submit():
    if state.box.strip():
        state.pending = state.box.strip()


def reset():
    state.history = []


def question_form(placeholder):
    with st.form("ask_form", clear_on_submit=True):
        a, b = st.columns([8, 1], vertical_alignment="center")
        a.text_input("Question", key="box", placeholder=placeholder,
                     label_visibility="collapsed")
        b.form_submit_button("↑", on_click=submit, use_container_width=True)


status = st.empty()
if state.pending:
    q, state.pending = state.pending, None
    try:
        with status, st.spinner("Searching the repository..."):
            answer, evidence = get_answer(q)
    except Exception as e:
        answer, evidence = f"Something went wrong: {e}", []
    state.history.append((q, answer, evidence))

left, right = st.columns([1, 1.1])

with left, st.container(key="left"):
    st.markdown('<div class="bar"><span>[ ORACLE ONBOARD ]</span>'
                '<span>Repository assistant</span></div>', unsafe_allow_html=True)

    if not state.history:
        st.markdown(
            '<div class="kicker">Evidence-backed repository assistant.</div>'
            '<div class="hero">The repo answers.<br>With proof.</div>'
            '<div class="sub">Ask questions about the indexed repository. '
            'Answers show the evidence they came from.</div>',
            unsafe_allow_html=True)
        a, b, _ = st.columns([1.2, 1.2, 1])
        a.button("Start asking →", key="start", on_click=ask,
                 args=("What does this project do?",))
        with b:
            show_how = st.button("How it works", key="how")
        if show_how:
            st.info("Your question is searched in the code and history. "
                    "Each claim is then labelled and checked against its evidence.")
        st.markdown(
            '<div class="steps">'
            '<div><b>001 / Ask</b>Type a question in plain words.</div>'
            '<div><b>002 / Search</b>Relevant code is looked up.</div>'
            '<div><b>003 / Verify</b>Check the cited evidence.</div></div>',
            unsafe_allow_html=True)
    else:
        for i, (q, answer, _) in enumerate(state.history):
            st.markdown(f'<div class="asked">{html.escape(q)}</div>', unsafe_allow_html=True)
            with st.container(key="answer" if i == len(state.history) - 1 else f"old{i}",
                              border=True):
                st.markdown(answer)
        question_form("Ask a follow-up...")
        st.button("New chat", key="new", on_click=reset)

with right, st.container(key="right"):
    if not state.history:
        st.markdown('<div class="dim"><span>~/indexed-repository</span><span>ready</span></div>'
                    '<div style="height:18vh"></div>', unsafe_allow_html=True)
        st.markdown("Try one of these:")
        examples = ["What does this project do?",
                    "How does requests handle redirects?",
                    "Which issues should a beginner start with?"]
        for i, q in enumerate(examples):
            st.button(f"> {q}", key=f"ex{i}", on_click=ask, args=(q,),
                      use_container_width=True)
        st.markdown('<div style="height:14vh"></div>', unsafe_allow_html=True)
        question_form("Ask a question about this repository...")
    else:
        st.markdown("EVIDENCE")
        items = state.history[-1][2]
        if not items:
            st.markdown("No sources returned.")
        for i, (name, snippet) in enumerate(items, 1):
            with st.expander(f"[{i}] {name}", expanded=True):
                st.code(snippet)