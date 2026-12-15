"""Run with streamlit run app.py from the project directory."""
import sqlite3
from html import escape

import dspy
import pandas as pd
import streamlit as st

from engines import IDS, NAMES, DATA, retrieve
from review_policy import review_proposal, findings
from synthesis import lm, program, model_input

st.set_page_config(page_title="Supplier review", layout="wide")
st.markdown("""
<style>
.stApp {background:#f5f7fa;color:#142f42}
.block-container {max-width:1280px;padding-top:3.3rem}
h1,h2,h3 {letter-spacing:-.035em;color:#123347}
[data-testid="stVerticalBlockBorderWrapper"],[data-testid="stMetric"] {
 background:white;border:1px solid #dce5ea;border-radius:14px;padding:16px}
[data-testid="stMetricValue"]{font-weight:650;color:#115c62}
.banner{border-radius:14px;padding:18px 24px;margin:8px 0 14px;line-height:1.65}
.flag{background:#fff1da;color:#803b09;border-left:5px solid #d98120}
.clear{background:#dcf4ec;color:#07584a;border-left:5px solid #168975}
.kicker{font-size:12px;letter-spacing:.15em;font-weight:700;color:#14716d}
</style>""", unsafe_allow_html=True)


def label(sid):
    return f"{NAMES[IDS.index(sid)]} · {sid}"


def receipts(sid):
    with sqlite3.connect((DATA/"risk.db").as_uri()+"?mode=ro", uri=True) as db:
        return pd.read_sql_query("SELECT * FROM receipts WHERE supplier=? ORDER BY due", db, params=(sid,))


def evidence_for(sid, search):
    results = retrieve(sid, search)
    return [value for value, _ in results], [elapsed for _, elapsed in results]


def show_evidence(contexts, timings):
    for column, heading, value, elapsed in zip(st.columns(3), ["Delivery records", "Inspection & contracts", "Backup network"], contexts, timings):
        with column.container(border=True):
            st.markdown(f"**{heading}**")
            if heading == "Inspection & contracts" and value.startswith("[FAISS/BM25] "):
                for passage in value.removeprefix("[FAISS/BM25] ").split(" | "):
                    st.write(passage)
                st.caption("FAISS + BM25")
            else:
                st.write(value)
            st.caption(f"{elapsed:.3f} s")


def stats(frame):
    return [len(frame), int((frame.days_late > 0).sum()),
            100*(frame.days_late == 0).mean(), 100*frame.defects.sum()/frame.units.sum()]


st.markdown('<div class="kicker">PROCUREMENT / SUPPLIER RISK</div>', unsafe_allow_html=True)
st.title("Supplier review")
st.caption("24 synthetic suppliers · Weekly receipts through 5 December 2026")
left, right = st.columns([2,3])
sid = left.selectbox("Supplier", IDS, format_func=label)
query = right.text_input("Search reports and contracts", "cracked damaged seals lot inspection",
                         help="Search within each supplier. The review covers the supplier as a whole and always includes the inspection.")
if not (DATA/"risk.db").exists():
    st.info("Delivery records unavailable. Run python engines.py to generate the project data.")
overview, compare, questions = st.tabs(["Risk review", "Compare suppliers", "Ask about deliveries"])
with overview:
    if st.session_state.get("selection") != (sid,query):
        st.session_state.selection = (sid,query)
        st.session_state.pop("proposal", None)
        st.session_state.current = evidence_for(sid,query)
    if st.button("Run AI review", type="primary"):
        st.session_state.current = evidence_for(sid,query)
        st.session_state.pop("proposal", None)
        try:
            module = program()
            module.load(str(DATA/"compiled.json"))
            with st.spinner("Checking the three sources…"), dspy.context(lm=lm("student")):
                st.session_state.proposal = module(evidence=model_input(sid, st.session_state.current[0]))
        except Exception as exc:
            st.warning(f"Model unavailable ({type(exc).__name__}). Evidence and policy checks are shown below.")
    contexts, times = st.session_state.current
    proposal = st.session_state.get("proposal")
    reasons = findings(sid, contexts)
    title = "Review needed" if reasons else "No policy triggers"
    if proposal:
        outcome = review_proposal(sid, contexts, proposal)
        title, reasons = outcome.decision, outcome.reasons
    theme = "flag" if reasons or title == "FLAG" else "clear"
    explanation = " ".join(reasons) or (proposal.rationale if proposal else "Run the AI review to request a recommendation.")
    st.markdown(f'<div class="banner {theme}"><b>{escape(title)} · {label(sid)}</b><br>{escape(explanation)}</div>',unsafe_allow_html=True)
    if proposal:
        if outcome.warning:
            st.warning(outcome.warning)
        with st.expander("Original DSPy recommendation", expanded=bool(outcome.warning)):
            st.write(proposal.decision, proposal.rationale, proposal.citation)
    try:
        frame = receipts(sid)
        if not frame.empty:
            total, late, on_time, defective = stats(frame)
            for col, name, value in zip(st.columns(4), ["Shipments", "Late deliveries", "On time", "Defective units"],
                                         [total, late, f"{on_time:.1f}%", f"{defective:.2f}%"]):
                col.metric(name,value)
    except (sqlite3.Error, pd.errors.DatabaseError):
        frame = pd.DataFrame()
    st.subheader("Evidence by source")
    show_evidence(contexts, times)
    if not frame.empty:
        st.subheader("Delivery history")
        st.bar_chart(frame, x="due", y="days_late", color="#167b79",height=180,
                     x_label="Promised date", y_label="Days late")
        with st.expander("Inspect receipt rows"):
            st.dataframe(frame,hide_index=True)
with compare:
    other = st.selectbox("Compare with", [key for key in IDS if key != sid],format_func=label)
    try:
        tables = [receipts(key) for key in (sid,other)]
        if any(table.empty for table in tables):
            raise ValueError("Missing receipts")
        comparison = pd.DataFrame([stats(table) for table in tables],index=[label(sid),label(other)],
                                  columns=["Shipments","Late","On time (%)","Defects (%)"])
        st.dataframe(comparison.style.format({"On time (%)":"{:.1f}", "Defects (%)":"{:.2f}"}))
        st.bar_chart(comparison[["On time (%)"]],horizontal=True,color="#167b79",height=180)
    except (sqlite3.Error, pd.errors.DatabaseError, ValueError):
        st.info("Receipt comparison is unavailable.")
    if st.session_state.get("peer_key") != (other,query):
        st.session_state.peer = evidence_for(other,query)[0]
        st.session_state.peer_key = (other,query)
    for col,key,values in zip(st.columns(2),[sid,other],[contexts,st.session_state.peer]):
        with col.container(border=True):
            st.subheader(label(key))
            st.write(values[2])
            for passage in values[1].removeprefix("[FAISS/BM25] ").split(" | "):
                st.write(passage)
            triggers = findings(key,values)
            if triggers:
                st.warning(" ".join(triggers))
            else:
                st.success("No policy triggers")
with questions:
    question = st.text_input("Delivery question", "How many deliveries were late?")
    if st.button("Query receipts"):
        from receipt_query import answer
        try:
            statement, records = answer(sid, question)
            st.code(statement, language="sql")
            st.dataframe(records)
        except Exception as exc:
            st.error(f"Could not answer this delivery question ({type(exc).__name__}).")
