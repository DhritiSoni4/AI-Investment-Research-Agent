from collections.abc import Callable
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.domain.research import AgentArtifact, ResearchEvent, ResearchSession
from app.infrastructure.database import SessionLocal
from app.infrastructure.tools.models import ResolvedCompany, ToolFailure, ToolSource
from app.infrastructure.tools.sec_edgar import SecEdgarTool
from app.infrastructure.tools.yahoo_finance import YahooFinanceTool
from app.services.filing_rag import chunk_filing, html_to_text, retrieve_passages
from app.services.report_synthesis import AnthropicReportModel, build_evidence, synthesize_report


class ResearchAlreadyExecutedError(Exception):
    """Raised when a caller requests an unsafe duplicate execution."""


class ResearchExecutionNotFoundError(Exception):
    """Raised when an execution target does not exist."""


class ResearchTools:
    def __init__(self) -> None:
        settings = get_settings()
        self.finance = YahooFinanceTool(
            timeout_seconds=settings.research_http_timeout_seconds,
            user_agent=settings.research_user_agent,
        )
        self.sec = SecEdgarTool(
            timeout_seconds=settings.research_http_timeout_seconds,
            user_agent=settings.research_user_agent,
        )

    def close(self) -> None:
        self.finance.close()
        self.sec.close()


def request_execution(db: Session, session_id: UUID) -> ResearchSession:
    session = db.get(ResearchSession, session_id)
    if session is None:
        raise ResearchExecutionNotFoundError
    if session.status != "planned":
        raise ResearchAlreadyExecutedError
    session.status = "queued"
    _record_event(
        db,
        session.id,
        "research.queued",
        "Research execution queued",
        "Specialist agents will run with source-attributed tools.",
    )
    db.commit()
    return session


def execute_research(session_id: UUID) -> None:
    """Run deterministic specialist agents in a background worker thread.

    The agents only summarize tool payloads. They do not generate unsupported factual claims.
    """
    db = SessionLocal()
    tools = ResearchTools()
    try:
        session = db.get(ResearchSession, session_id)
        if session is None or session.status != "queued":
            return
        session.status = "running"
        _record_event(
            db,
            session.id,
            "research.running",
            "Research execution started",
            "Resolving the company and collecting primary sources.",
        )
        db.commit()

        try:
            company = tools.finance.resolve_company(session.query)
        except ToolFailure as error:
            session.status = "failed"
            _record_event(
                db, session.id, "research.failed", "Company resolution failed", str(error)
            )
            db.commit()
            return

        context: dict[str, Any] = {}
        session_events: list[
            tuple[str, Callable[[ResolvedCompany], tuple[str, dict[str, Any], list[ToolSource]]]]
        ] = [
            ("company_profile", lambda resolved: _company_profile_agent(tools, resolved)),
            ("financial_analysis", lambda resolved: _financial_analysis_agent(tools, resolved)),
            ("sec_filings", lambda resolved: _sec_filing_agent(tools, resolved, context)),
            (
                "filing_retrieval",
                lambda resolved: _filing_retrieval_agent(tools, resolved, context),
            ),
            ("news", lambda resolved: _news_agent(tools, resolved)),
            ("sentiment", lambda resolved: _sentiment_agent(tools, resolved)),
        ]
        failures = 0
        for agent_name, agent in session_events:
            _record_event(
                db,
                session.id,
                "agent.started",
                f"{agent_name.replace('_', ' ').title()} started",
                None,
                {"agent": agent_name},
            )
            db.commit()
            try:
                summary, output, sources = agent(company)
                artifact_status = "completed"
            except ToolFailure as error:
                failures += 1
                summary, output, sources = (
                    str(error),
                    {"ticker": company.ticker, "error": str(error)},
                    [],
                )
                artifact_status = "failed"
            db.add(
                AgentArtifact(
                    research_session_id=session.id,
                    agent_name=agent_name,
                    status=artifact_status,
                    summary=summary,
                    output=output,
                    sources=[source.model_dump(mode="json") for source in sources],
                )
            )
            _record_event(
                db,
                session.id,
                f"agent.{artifact_status}",
                f"{agent_name.replace('_', ' ').title()} {artifact_status}",
                summary,
                {"agent": agent_name},
            )
            db.commit()

        failures += _run_committee(db, session, company)
        session.status = "completed" if failures == 0 else "partial_failure"
        _record_event(
            db,
            session.id,
            "research.completed",
            "Research collection finished",
            "All available specialist artifacts are ready."
            if failures == 0
            else "Some source providers were unavailable; inspect affected artifacts.",
        )
        db.commit()
    except Exception as error:  # Defensive worker boundary: persist a safe public failure event.
        db.rollback()
        session = db.get(ResearchSession, session_id)
        if session is not None:
            session.status = "failed"
            _record_event(
                db, session.id, "research.failed", "Research execution failed", type(error).__name__
            )
            db.commit()
    finally:
        tools.close()
        db.close()


def _run_committee(db: Session, session: ResearchSession, company: ResolvedCompany) -> int:
    """Synthesize the cited committee report. Returns 1 if it was attempted and failed."""
    settings = get_settings()
    if not settings.anthropic_api_key:
        _record_event(
            db,
            session.id,
            "agent.skipped",
            "Investment Committee skipped",
            "ANTHROPIC_API_KEY is not configured.",
        )
        db.commit()
        return 0
    _record_event(
        db,
        session.id,
        "agent.started",
        "Investment Committee started",
        None,
        {"agent": "investment_committee"},
    )
    db.commit()
    db.refresh(session)
    evidence = build_evidence(
        [
            {
                "agent_name": a.agent_name,
                "status": a.status,
                "output": a.output,
                "sources": a.sources,
            }
            for a in session.artifacts
        ]
    )
    try:
        verified = synthesize_report(
            AnthropicReportModel(settings.anthropic_api_key, settings.anthropic_model),
            company.ticker,
            evidence,
        )
    except Exception as error:  # Model/API errors must not discard the collected artifacts.
        _record_event(
            db, session.id, "agent.failed", "Investment Committee failed", type(error).__name__
        )
        db.commit()
        return 1
    cited = {
        i
        for claim in (
            *verified.report.bull_case,
            *verified.report.bear_case,
            *verified.report.risks,
        )
        for i in claim.evidence_ids
    }
    output = verified.model_dump(mode="json")
    output["evidence"] = [
        {
            "id": e.id,
            "text": e.text,
            "source_url": e.source_url,
            "source_title": e.source_title,
            "publisher": e.publisher,
        }
        for e in evidence
        if e.id in cited
    ]
    sources = {
        e.source_url: {"title": e.source_title, "url": e.source_url, "publisher": e.publisher}
        for e in evidence
        if e.id in cited and e.source_url
    }
    db.add(
        AgentArtifact(
            research_session_id=session.id,
            agent_name="investment_committee",
            status="completed",
            summary=verified.report.summary,
            output=output,
            sources=list(sources.values()),
        )
    )
    _record_event(
        db,
        session.id,
        "agent.completed",
        "Investment Committee completed",
        f"Rating {verified.report.rating}; "
        f"{verified.grounding_rate:.0%} of claims verified against evidence.",
        {"agent": "investment_committee", "grounding_rate": verified.grounding_rate},
    )
    db.commit()
    return 0


def _record_event(
    db: Session,
    session_id: UUID,
    event_type: str,
    title: str,
    detail: str | None,
    payload: dict[str, Any] | None = None,
) -> None:
    sequence = db.scalar(
        select(func.coalesce(func.max(ResearchEvent.sequence), 0) + 1).where(
            ResearchEvent.research_session_id == session_id
        )
    )
    db.add(
        ResearchEvent(
            research_session_id=session_id,
            sequence=sequence,
            type=event_type,
            title=title,
            detail=detail,
            payload=payload,
        )
    )


def _company_profile_agent(
    tools: ResearchTools, company: ResolvedCompany
) -> tuple[str, dict[str, Any], list[ToolSource]]:
    profile, sources = tools.sec.company_profile(company.ticker)
    output = {
        "ticker": company.ticker,
        "company_name": company.name,
        "exchange": profile.get("exchange") or company.exchange,
        "industry": profile.get("sic_description"),
        "fiscal_year_end": profile.get("fiscal_year_end"),
        "state_of_incorporation": profile.get("state_of_incorporation"),
        "website": profile.get("website"),
        "filer_category": profile.get("category"),
    }
    return f"SEC company profile collected for {company.name} ({company.ticker}).", output, sources


def _growth_pct(series: list[dict[str, Any]]) -> float | None:
    if len(series) < 2 or not series[-2]["value"]:
        return None
    return round((float(series[-1]["value"]) / float(series[-2]["value"]) - 1) * 100, 1)


def _financial_analysis_agent(
    tools: ResearchTools, company: ResolvedCompany
) -> tuple[str, dict[str, Any], list[ToolSource]]:
    series, sources = tools.sec.annual_financials(company.ticker)

    def latest(name: str) -> float | None:
        return series[name][-1]["value"] if series.get(name) else None

    revenue, net_income = latest("revenue"), latest("net_income")
    ocf, capex = latest("operating_cash_flow"), latest("capital_expenditure")
    last = series["revenue"] or series["net_income"]
    history = []
    for point in series["revenue"] or series["net_income"]:
        row: dict[str, Any] = {"fiscal_year_end": point["end"]}
        for name in ("revenue", "net_income"):
            match = next((p for p in series.get(name, []) if p["end"] == point["end"]), None)
            if match:
                row[name] = match["value"]
        history.append(row)
    output = {
        "ticker": company.ticker,
        "fiscal_year_end": last[-1]["end"],
        "revenue": revenue,
        "gross_profit": latest("gross_profit"),
        "operating_income": latest("operating_income"),
        "net_income": net_income,
        "operating_cash_flow": ocf,
        "free_cash_flow": (ocf - capex) if ocf is not None and capex is not None else None,
        "cash": latest("cash"),
        "total_assets": latest("total_assets"),
        "total_liabilities": latest("total_liabilities"),
        "revenue_growth_pct": _growth_pct(series["revenue"]),
        "net_income_growth_pct": _growth_pct(series["net_income"]),
        "net_margin_pct": round(net_income / revenue * 100, 1)
        if revenue and net_income is not None
        else None,
        "history": history,
    }
    return (
        f"Audited annual metrics collected from SEC filings for {company.ticker} "
        f"(fiscal year ended {last[-1]['end']}).",
        output,
        sources,
    )


def _sec_filing_agent(
    tools: ResearchTools, company: ResolvedCompany, context: dict[str, Any]
) -> tuple[str, dict[str, Any], list[ToolSource]]:
    filings, sources = tools.sec.latest_filings(company.ticker)
    context["filings"] = filings
    return (
        f"Found {len(filings)} recent 10-K/10-Q filings for {company.ticker}.",
        {"ticker": company.ticker, "filings": filings},
        sources,
    )


def _filing_retrieval_agent(
    tools: ResearchTools, company: ResolvedCompany, context: dict[str, Any]
) -> tuple[str, dict[str, Any], list[ToolSource]]:
    """Retrieve themed passages (business, risks, performance, liquidity) from the latest 10-K."""
    annual = next((f for f in context.get("filings", []) if f["form"] == "10-K"), None)
    if annual is None:
        raise ToolFailure(
            f"No recent 10-K filing is available to retrieve from for {company.ticker}"
        )
    chunks = chunk_filing(html_to_text(tools.sec.filing_html(annual["url"])))
    if not chunks:
        raise ToolFailure("The latest 10-K could not be parsed into readable sections")
    passages = retrieve_passages(chunks)
    for passage in passages:
        passage["form"] = "10-K"
    source = ToolSource(
        title=f"Form 10-K filed {annual['filing_date']}",
        url=annual["url"],
        publisher="U.S. Securities and Exchange Commission",
    )
    return (
        f"Indexed {len(chunks)} sections of the latest 10-K; retrieved {len(passages)} passages.",
        {
            "ticker": company.ticker,
            "filing_date": annual["filing_date"],
            "chunks_indexed": len(chunks),
            "passages": passages,
            "method": "BM25 lexical retrieval over the 10-K text; no embeddings.",
        },
        [source],
    )


def _news_agent(
    tools: ResearchTools, company: ResolvedCompany
) -> tuple[str, dict[str, Any], list[ToolSource]]:
    articles, sources = tools.finance.news(company.ticker)
    categories: dict[str, list[dict[str, Any]]] = {
        "earnings": [],
        "ai": [],
        "partnerships": [],
        "regulation": [],
        "other": [],
    }
    for article in articles:
        title = article["title"].lower()
        category = (
            "earnings"
            if "earnings" in title
            else "ai"
            if " ai" in title or "artificial intelligence" in title
            else "partnerships"
            if "partner" in title
            else "regulation"
            if any(word in title for word in ("regulat", "antitrust", "lawsuit"))
            else "other"
        )
        categories[category].append(article)
    return (
        f"Collected {len(articles)} recent news articles for {company.ticker}.",
        {"ticker": company.ticker, "categories": categories},
        sources,
    )


def _sentiment_agent(
    tools: ResearchTools, company: ResolvedCompany
) -> tuple[str, dict[str, Any], list[ToolSource]]:
    articles, sources = tools.finance.news(company.ticker)
    positive = ("beat", "growth", "record", "upgrade", "surge", "profit")
    negative = ("miss", "lawsuit", "cut", "decline", "risk", "downgrade")
    scores = {"bullish": 0, "bearish": 0, "neutral": 0}
    for article in articles:
        title = article["title"].lower()
        scores[
            "bullish"
            if any(word in title for word in positive)
            else "bearish"
            if any(word in title for word in negative)
            else "neutral"
        ] += 1
    total = sum(scores.values()) or 1
    output = {
        "ticker": company.ticker,
        "article_count": len(articles),
        **{key: round(value * 100 / total, 1) for key, value in scores.items()},
        "method": "Deterministic headline keyword classification; not analyst sentiment.",
    }
    return (
        f"Headline sentiment classified from {len(articles)} source-attributed articles.",
        output,
        sources,
    )
