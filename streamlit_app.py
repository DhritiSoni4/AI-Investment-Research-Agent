"""AlphaAgent, Streamlit edition: the same agents and grounding verifier as the FastAPI app, no database needed.

Run: ``streamlit run streamlit_app.py``. The evidence agents (SEC EDGAR XBRL, 10-K retrieval, Yahoo headlines)
need no API key. The Claude committee report is optional and uses a key you paste in the sidebar (kept in
this browser session only, never stored).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent / "backend"))
os.environ.setdefault(
    "RESEARCH_USER_AGENT", "AlphaAgent-demo (+https://github.com/DhritiSoni4/AI-Investment-Research-Agent)"
)
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")

from app.infrastructure.tools.models import ToolFailure  # noqa: E402
from app.services import research_execution as rx  # noqa: E402
from app.services.report_synthesis import (  # noqa: E402
    AnthropicReportModel,
    Claim,
    CommitteeReport,
    build_evidence,
    synthesize_report,
    verify_report,
)

st.set_page_config(page_title="AlphaAgent", page_icon="📈", layout="wide")
st.markdown(
    """<style>.block-container{padding-top:1.6rem;max-width:1200px}
    .tag{display:inline-block;padding:1px 8px;border-radius:10px;font-size:.78rem;background:#1f2a44;color:#9db4ff}
    .ok{color:#3ddc97}.bad{color:#ff6b6b}</style>""",
    unsafe_allow_html=True,
)

AGENTS = [
    ("company_profile", lambda t, c, ctx: rx._company_profile_agent(t, c)),
    ("financial_analysis", lambda t, c, ctx: rx._financial_analysis_agent(t, c)),
    ("sec_filings", lambda t, c, ctx: rx._sec_filing_agent(t, c, ctx)),
    ("filing_retrieval", lambda t, c, ctx: rx._filing_retrieval_agent(t, c, ctx)),
    ("news", lambda t, c, ctx: rx._news_agent(t, c)),
]


@st.cache_data(show_spinner=False, ttl=3600)
def collect(query: str) -> dict[str, Any]:
    """Run the evidence agents once per company (cached for an hour to stay polite to SEC)."""
    tools = rx.ResearchTools()
    artifacts: list[dict[str, Any]] = []
    try:
        company = tools.finance.resolve_company(query)
        context: dict[str, Any] = {}
        for name, run in AGENTS:
            try:
                summary, output, sources = run(tools, company, context)
                status = "completed"
            except ToolFailure as error:
                summary, output, sources, status = str(error), {"error": str(error)}, [], "failed"
            artifacts.append(
                {
                    "agent_name": name,
                    "status": status,
                    "summary": summary,
                    "output": output,
                    "sources": [s.model_dump(mode="json") for s in sources],
                }
            )
        return {"company": company.model_dump(mode="json"), "artifacts": artifacts, "error": None}
    except ToolFailure as error:
        return {"company": None, "artifacts": [], "error": str(error)}
    finally:
        tools.close()


def artifact(data: dict[str, Any], name: str) -> dict[str, Any] | None:
    return next((a for a in data["artifacts"] if a["agent_name"] == name), None)


def money(value: float | None) -> str:
    if value is None:
        return "n/a"
    for suffix, scale in (("T", 1e12), ("B", 1e9), ("M", 1e6)):
        if abs(value) >= scale:
            return f"${value / scale:,.2f}{suffix}"
    return f"${value:,.0f}"


# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.markdown("### AlphaAgent")
    st.caption("Every claim an LLM makes must cite evidence, and code checks it.")
    query = st.text_input("Company or ticker", "Apple")
    run = st.button("Run research", type="primary", width="stretch")
    st.divider()
    api_key = st.text_input(
        "Anthropic API key (optional)",
        type="password",
        help="Only needed for the Claude committee report. Used for this session, never stored.",
    )
    st.caption("Not investment advice. Evidence is from SEC EDGAR and Yahoo Finance headlines.")

st.markdown("## AlphaAgent: grounded equity research")
st.caption(
    "Specialist agents gather primary-source evidence; a verifier drops any claim whose citation is invalid "
    "or whose numbers the cited evidence does not support."
)

if run:
    st.session_state["query"] = query
query = st.session_state.get("query")
if not query:
    st.info("Enter a company in the sidebar and press **Run research** (try Apple, Microsoft or NVIDIA).")
    st.stop()

with st.spinner(f"Collecting SEC filings, financials and headlines for {query}..."):
    data = collect(query)
if data["error"]:
    st.error(f"Could not resolve '{query}': {data['error']}")
    st.stop()

company = data["company"]
st.markdown(f"### {company['name']} ({company['ticker']})")
evidence = build_evidence(data["artifacts"])
tab_ev, tab_ground, tab_report = st.tabs(["Evidence", "Grounding check", "Committee report"])

# ---------------------------------------------------------------- evidence
with tab_ev:
    done = sum(a["status"] == "completed" for a in data["artifacts"])
    st.caption(f"{done} of {len(data['artifacts'])} agents completed · {len(evidence)} numbered evidence items")
    fin = artifact(data, "financial_analysis")
    if fin and fin["status"] == "completed":
        out = fin["output"]
        k = st.columns(4)
        k[0].metric("Revenue (latest FY)", money(out.get("revenue")))
        k[1].metric("Net income", money(out.get("net_income")))
        k[2].metric("Revenue growth", f"{out['revenue_growth_pct']}%" if out.get("revenue_growth_pct") is not None else "n/a")
        k[3].metric("Fiscal year end", str(out.get("fiscal_year_end", "n/a")))
        hist = pd.DataFrame(out.get("history", []))
        if not hist.empty and "revenue" in hist:
            fig = go.Figure(go.Bar(x=hist["fiscal_year_end"], y=hist["revenue"] / 1e9, marker_color="#6c8cff", name="Revenue"))
            if "net_income" in hist:
                fig.add_trace(go.Bar(x=hist["fiscal_year_end"], y=hist["net_income"] / 1e9, marker_color="#3ddc97", name="Net income"))
            fig.update_layout(height=300, barmode="group", yaxis_title="$ billions", margin=dict(l=10, r=10, t=10, b=10))
            st.plotly_chart(fig, width="stretch")
    elif fin:
        st.warning(fin["summary"])

    ret = artifact(data, "filing_retrieval")
    if ret and ret["status"] == "completed":
        st.markdown("**10-K passages retrieved by BM25** (verbatim filing text; this is the retrieval half of RAG)")
        st.caption(ret["summary"] + " " + ret["output"].get("method", ""))
        for p in ret["output"]["passages"]:
            with st.expander(f"{p['theme']} · {p['section']} · BM25 {p['score']}"):
                st.write(p["text"])
    elif ret:
        st.warning(ret["summary"])

    news = artifact(data, "news")
    if news and news["status"] == "completed":
        st.markdown("**Recent headlines**")
        for category, articles in news["output"]["categories"].items():
            for article in articles:
                st.markdown(f"- `{category}` [{article['title']}]({article.get('url', '')})")

    st.markdown("**Numbered evidence list handed to the model**")
    st.dataframe(
        pd.DataFrame([{"id": e.id, "evidence": e.text[:220], "source": e.publisher} for e in evidence]),
        hide_index=True,
        width="stretch",
    )

# ---------------------------------------------------------------- grounding check
with tab_ground:
    st.markdown(
        "The verifier is plain code, not another model. A claim survives only if it cites real evidence ids and "
        "every number in it appears in the **cited** evidence (within 1%). Edit the claims below and see."
    )
    fin_items = [e for e in evidence if e.text.startswith("financial_analysis.revenue =")]
    rev = fin_items[0] if fin_items else (evidence[0] if evidence else None)
    default = ""
    if rev:
        value = rev.values[0] if rev.values else 0
        default = (
            f"{rev.id}: Latest annual revenue was {money(value)}.\n"
            f"{rev.id}: Revenue was {money(value * 1.8)}, nearly double what the filings show.\n"
            f": Management expects margins to expand next year.\n"
            f"999: Net income hit a record {money(value * 0.9)}."
        )
    st.caption("Format: `evidence ids (comma separated): claim text`. Try changing a number or an id.")
    text = st.text_area("Claims", default, height=150)
    claims: list[Claim] = []
    for line in text.splitlines():
        if ":" not in line:
            continue
        ids, _, body = line.partition(":")
        try:
            id_list = [int(i) for i in ids.replace(" ", "").split(",") if i]
        except ValueError:
            continue
        if len(body.strip()) >= 3:
            claims.append(Claim(text=body.strip()[:400], evidence_ids=id_list))
    if claims and evidence:
        verified = verify_report(
            CommitteeReport(rating="neutral", confidence=0.5, summary="demo", bull_case=claims[:6]), evidence
        )
        st.metric("Grounding rate", f"{verified.grounding_rate:.0%}")
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("<span class='ok'>**Kept**</span>", unsafe_allow_html=True)
            for claim in verified.report.bull_case:
                st.markdown(f"- {claim.text} `[{', '.join(map(str, claim.evidence_ids))}]`")
        with c2:
            st.markdown("<span class='bad'>**Dropped**</span>", unsafe_allow_html=True)
            for drop in verified.dropped:
                st.markdown(f"- {drop.text}  \n  *{drop.reason}*")
        st.caption("The check validates ids and numbers, not whether a sentence is faithful in meaning.")

# ---------------------------------------------------------------- committee report
with tab_report:
    if not api_key:
        st.info("Paste an Anthropic API key in the sidebar to have Claude write a bull/bear/risk report from the "
                "evidence above. It still goes through the verifier, so unsupported claims are dropped and listed.")
    elif st.button("Generate committee report"):
        try:
            model = AnthropicReportModel(api_key, "claude-sonnet-5-5")
            with st.spinner("Claude is writing from the evidence only..."):
                result = synthesize_report(model, company["ticker"], evidence)
            rep = result.report
            st.markdown(f"**Rating: {rep.rating}** · confidence {rep.confidence:.0%} · grounding {result.grounding_rate:.0%}")
            st.write(rep.summary)
            for title, items in (("Bull case", rep.bull_case), ("Bear case", rep.bear_case), ("Risks", rep.risks)):
                st.markdown(f"**{title}**")
                for claim in items:
                    st.markdown(f"- {claim.text} `[{', '.join(map(str, claim.evidence_ids))}]`")
            if result.dropped:
                st.markdown("**Dropped by the verifier**")
                for drop in result.dropped:
                    st.markdown(f"- {drop.text}  \n  *{drop.reason}*")
            st.caption(result.disclaimer)
        except Exception as error:  # noqa: BLE001 - show any API/key problem to the user
            st.error(f"Could not generate the report: {type(error).__name__}")
