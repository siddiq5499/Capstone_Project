import json
from pathlib import Path
from time import monotonic
import streamlit as st
from guards import guard, RateLimiter
from rag import build_store, answer, FALLBACK, REFUSAL


@st.cache_resource
def load_store(strategy):
    return build_store(strategy)


st.title("Airtel Care Desk")
st.caption("Offline demo using fictional telecom policies")
choice = json.loads(Path("outputs/rag_choice.json").read_text())
store = load_store(choice["strategy"])
if "history" not in st.session_state:
    st.session_state.history = []
    st.session_state.limiter = RateLimiter()
question = st.text_input("Ask the care desk", key="question")
if st.button("Ask", key="ask"):
    decision = guard(question)
    if decision != "allow":
        outcome = "Blocked: " + decision
        st.warning(outcome)
    elif not st.session_state.limiter.allow(monotonic()):
        outcome = "Too many questions. Please wait a minute."
        st.warning(outcome)
    else:
        outcome = answer(question, store, choice["k"], choice["threshold"])
        if outcome in (FALLBACK, REFUSAL):
            st.error(outcome)
        else:
            st.success(outcome)
    st.session_state.history.append((question, outcome))
st.sidebar.markdown("### Question history")
for q, reply in reversed(st.session_state.history):
    st.sidebar.markdown("**Question**")
    st.sidebar.text(q)
    st.sidebar.markdown(reply)
    st.sidebar.divider()
