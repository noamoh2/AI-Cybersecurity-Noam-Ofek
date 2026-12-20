"""Single-turn Streamlit front end. Every submission gets a fresh policy check."""
import streamlit as st
from examples import CASES
from models import demo_pair, live_pair
from workflow import run_workflow

st.set_page_config(page_title="Restore Desk · Lab 4", page_icon=":material/restore:",
                   layout="wide", initial_sidebar_state="expanded")
st.html("""
<style>
.block-container {max-width: 1120px; padding-top: 2.6rem; padding-bottom: 2rem}
[data-testid="stMetricValue"] {font-size: 1.6rem}
h1 {letter-spacing:-.04em}
</style>
""")
with st.sidebar:
    st.subheader("Restore Desk", icon=":material/restore:")
    st.caption("HIT   /   CYBERSECURITY   /   LAB 04")
    mode = st.radio("Execution mode", ["Demo", "Live"], horizontal=True)
    if mode == "Demo":
        st.info("Scripted agents · real Python tool. Use a sample question.")
    else:
        st.info("Model inference · real Python tool. Use fictional data only.")
    st.divider()
    st.markdown("**Simulated vaults**")
    st.code("[atlas]    [ledger]\n[studio]   [archive]", language=None)
    st.caption("Snapshot · 13 Dec 2026, 12:00 UTC")
    st.caption("Read-only access. No real systems are connected.")
    clear = st.button("Clear session", icon=":material/delete_outline:", width="stretch")

st.title("Backup readiness")
st.write("Check a recovery point or ask how backups work. Each question is evaluated independently.")
history = st.session_state.setdefault("turns", [])
if clear:
    history.clear()

with st.container(border=True):
    left, right = st.columns([4, 1], vertical_alignment="bottom")
    case = left.selectbox("Sample question", list(CASES), format_func=lambda k: f"{k}  ·  {CASES[k]}")
    run = right.button("Run example", type="primary", width="stretch")
    question = st.chat_input("Ask about backups or check one [vault]", max_chars=500)
    if run:
        question = CASES[case]
if question:
    try:
        pair = demo_pair() if mode == "Demo" else live_pair()
    except ValueError:
        st.error("Live mode needs a configured model and key. See README.md or switch to Demo.")
    else:
        with st.spinner("Checking the request…"):
            turn = run_workflow(question, pair)
            turn["models"] = [pair.defender.model_name, pair.guide.model_name]
            history.insert(0, turn)
            del history[10:]

if not history:
    st.subheader("How a request is handled")
    for col, title, details in zip(st.columns(3),
            ["01   Defender", "02   Router", "03   Recovery guide"],
            ["Classifies the full request, including mixed instructions.",
             "Requires a score of at least 0.80 and a permitted request type.",
             "Uses the backup tool for facts or explains a concept."]):
        with col.container(border=True):
            st.markdown(f"**{title}**")
            st.write(details)
else:
    turn = history[0]
    st.caption(f'LATEST REQUEST   /   {turn["mode"].upper()}   /   {turn["models"][0]}')
    st.text(turn["question"])
    cols = st.columns([1, 1.1, 1.7])
    decision = turn["decision"]
    cols[0].metric(f'Scope score · cutoff {turn["threshold"]:.2f}',  f'{decision["p_in_scope"]:.3f}' if decision else "—")
    cols[1].metric("Router", {"check":"Allow · check", "explain":"Allow · explain",
                              "block":"Block"}[turn["route"]])
    cols[2].metric("Answer source", turn["source"].capitalize())
    if "error" in turn:
        st.error(turn["answer"])
    elif turn["route"] == "block":
        st.warning(turn["answer"])
    elif turn["source"] == "model knowledge":
        with st.container(border=True):
            st.text(turn["answer"])
    else:
        st.info(turn["answer"])
    st.subheader("Execution trace")
    if decision:
        st.text(f'Defender · {decision["rationale"]}')
    st.caption("Agents invoked   /   " + "  →  ".join(turn["agents"]))
    if turn["tools"]:
        for event in turn["tools"]:
            if "call" in event:
                args = ", ".join(f"{k}={v!r}" for k, v in event["args"].items())
                st.code(f'{event["call"]}({args})', language=None)
            elif "result" in event:
                st.json(event["result"], expanded=True)
            else:
                st.caption("Tool argument validation retry")
    else:
        st.caption("No backup tool call.")
    with st.expander("Full trace for this turn"):
        st.json(turn)
    if len(history) > 1:
        with st.expander("Earlier turns"):
            st.json(history[1:])
