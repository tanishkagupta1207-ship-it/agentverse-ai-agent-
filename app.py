import streamlit as st


# ============ BACKEND: sirf is function ko badlein ============
def get_answer(question: str):
    """Return (answer_markdown, evidence).
    evidence = list of (file_name, code_snippet)

    Example:
        result = your_rag_function(question)
        return result["answer"], [(s["file"], s["text"]) for s in result["sources"]]
    """
    return "Backend is not connected yet. Add your function in `get_answer()`.", []
# ==============================================================


st.set_page_config(page_title="Oracle Onboard", layout="wide")

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600&family=Geist+Mono:wght@400;500&display=swap');

.stApp {background:#f4f4f1 radial-gradient(#cfcfc9 1px, transparent 1px) 0 0/18px 18px; color:#111;}
header[data-testid="stHeader"] {background:transparent;}
.block-container {max-width:1400px; padding:3.5rem 2rem 8rem;}
.stApp p, .stApp h1, .stApp li {font-family:'Geist',sans-serif; color:#111;}
.mono {font-family:'Geist Mono',monospace; font-size:13px;}
.topbar {display:flex; justify-content:space-between; border:1px solid #111; background:#f4f4f1; padding:14px 20px; margin-bottom:20px;}
.stApp h1.hero {font-size:clamp(40px,5vw,68px); line-height:1; letter-spacing:-.04em; font-weight:600; padding:24px 0;}
.steps {display:grid; grid-template-columns:repeat(3,1fr); border:1px solid #111; background:#f4f4f1; margin-top:24px;}
.steps div {padding:16px; font-size:13px; font-family:'Geist Mono',monospace;}
.steps div + div {border-left:1px solid #111;}

/* dark right panel */
.st-key-panel {background:#0c0c0c; padding:24px; min-height:480px;}
.st-key-panel p, .st-key-panel summary {color:#ededea !important; font-family:'Geist Mono',monospace; font-size:13px;}
.st-key-panel button {background:#0c0c0c; border:1px solid #4a4a46; border-radius:0; justify-content:flex-start; padding:14px;}
.st-key-panel button:hover {border-color:#ededea;}
.st-key-panel [data-testid="stExpander"] details {border:1px solid #3a3a37; border-radius:0;}
.st-key-panel summary:hover, .st-key-panel summary svg {color:#fff !important; fill:#fff;}

[data-testid="stChatMessage"] {background:#fff; border:1px solid #111; border-radius:0; padding:16px;}
[data-testid="stChatInput"] > div {border:1px solid #111; border-radius:0; background:#fff;}
[data-testid="stBottomBlockContainer"], [data-testid="stBottom"] > div {background:#f4f4f1;}
</style>
""", unsafe_allow_html=True)

if "messages" not in st.session_state:
    st.session_state.messages = []

st.markdown('<div class="topbar mono"><b>[ ORACLE ONBOARD ]</b>'
            '<span>Evidence-backed repository assistant</span></div>', unsafe_allow_html=True)

left, right = st.columns([3, 2], gap="medium")

typed = st.chat_input("Ask a question about this repository...")
clicked = None

with right:
    with st.container(key="panel"):
        st.markdown("~/indexed-repository")
        st.markdown("Try one of these:")
        for q in ["What does this project do?", "Where is the entry point?", "How do I run it locally?"]:
            if st.button(f"> {q}", use_container_width=True):
                clicked = q
        evidence_area = st.container()

question = typed or clicked
if question:
    st.session_state.messages.append({"role": "user", "content": question})
    try:
        with st.spinner("Searching the repository..."):
            answer, evidence = get_answer(question)
    except Exception as e:
        answer, evidence = f"Something went wrong: {e}", []
    st.session_state.messages.append({"role": "assistant", "content": answer, "evidence": evidence})

with left:
    if not st.session_state.messages:
        st.markdown('<h1 class="hero">The repo answers.<br>With proof.</h1>', unsafe_allow_html=True)
        st.markdown("Ask questions about the indexed repository.")
        st.markdown('<div class="steps"><div>001 / Ask</div><div>002 / Search</div>'
                    '<div>003 / Verify</div></div>', unsafe_allow_html=True)
    for m in st.session_state.messages:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])

# evidence of the latest answer
if st.session_state.messages:
    with evidence_area:
        st.markdown("EVIDENCE")
        items = st.session_state.messages[-1].get("evidence", [])
        if not items:
            st.markdown("No sources returned.")
        for i, (name, snippet) in enumerate(items, 1):
            with st.expander(f"[{i}] {name}", expanded=True):
                st.code(snippet)