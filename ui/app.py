
import streamlit as st
from agent.agent_loop import run_agent

st.set_page_config(
    page_title="AgentVerse",
    page_icon="🤖",
    layout="wide"
)

st.title("🤖 AgentVerse")
st.subheader("AI-powered Repository Assistant")

st.write("Ask questions about your GitHub repository.")

question = st.chat_input("Ask a question about this repository...")

if question:
    st.chat_message("user").write(question)

    with st.chat_message("assistant"):
        with st.spinner("Analyzing your repository..."):
            try:
                result, downgrade_log, tool_trace = run_agent(question)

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

            except Exception as e:
                st.error(f"Something went wrong: {e}")
