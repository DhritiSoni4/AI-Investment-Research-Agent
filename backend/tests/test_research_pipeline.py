"""End-to-end pipeline run with fake external tools and a fake report model (no network)."""

from collections.abc import Generator
from typing import Any

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.domain.research import AgentArtifact, ResearchSession
from app.infrastructure.database import Base
from app.infrastructure.tools.models import ResolvedCompany, ToolFailure, ToolSource
from app.schemas.research import CreateResearchSessionRequest
from app.services import research_execution as execution
from app.services.research_sessions import create_research_session

FILING_HTML = (
    "<div>Item 1. Business</div><p>"
    + "Acme designs and sells industrial widgets to enterprise customers in many markets. " * 6
    + "</p><div>Item 1A. Risk Factors</div><p>"
    + "Competition is intense and supply chain disruption could adversely affect our results. " * 6
    + "</p><div>Item 7. Management's Discussion</div><p>"
    + "Revenue increased 25% to $2.0 billion primarily due to growth in demand and new products. "
    * 4
    + "</p>"
)
SEC_SOURCE = ToolSource(title="SEC", url="https://data.sec.gov/x", publisher="SEC")


class FakeFinance:
    def resolve_company(self, query: str) -> ResolvedCompany:
        return ResolvedCompany(ticker="ACME", name="Acme Corp", exchange="NASDAQ")

    def news(self, query: str) -> tuple[list[dict[str, Any]], list[ToolSource]]:
        article = {
            "title": "Acme posts record growth",
            "url": "https://news.example/1",
            "publisher": "N",
        }
        return [article], [ToolSource(title=article["title"], url=article["url"], publisher="N")]

    def close(self) -> None: ...


class FakeSec:
    fail_financials = False

    def company_profile(self, ticker: str) -> tuple[dict[str, Any], list[ToolSource]]:
        return {
            "sic_description": "Industrial widgets",
            "exchange": "Nasdaq",
            "fiscal_year_end": "1231",
        }, [SEC_SOURCE]

    def annual_financials(self, ticker: str) -> tuple[dict[str, Any], list[ToolSource]]:
        if self.fail_financials:
            raise ToolFailure("SEC EDGAR financial statements is unavailable")
        series = {
            "revenue": [
                {"end": "2023-12-31", "value": 1.6e9},
                {"end": "2024-12-31", "value": 2.0e9},
            ],
            "net_income": [
                {"end": "2023-12-31", "value": 2e8},
                {"end": "2024-12-31", "value": 3e8},
            ],
            "operating_cash_flow": [{"end": "2024-12-31", "value": 4e8}],
            "capital_expenditure": [{"end": "2024-12-31", "value": 1e8}],
        }
        return series | {
            k: []
            for k in (
                "gross_profit",
                "operating_income",
                "cash",
                "total_assets",
                "total_liabilities",
            )
        }, [SEC_SOURCE]

    def latest_filings(self, ticker: str) -> tuple[list[dict[str, Any]], list[ToolSource]]:
        url = "https://www.sec.gov/Archives/edgar/data/1/2/k.htm"
        return [{"form": "10-K", "accession": "0001", "filing_date": "2025-02-01", "url": url}], [
            SEC_SOURCE
        ]

    def filing_html(self, url: str) -> str:
        return FILING_HTML

    def close(self) -> None: ...


class FakeTools:
    sec = FakeSec()

    def __init__(self) -> None:
        self.finance = FakeFinance()

    def close(self) -> None: ...


class FakeModel:
    """Stands in for Claude: one grounded claim, one fabricated number, one with a bad citation."""

    seen: list[Any] = []

    def __init__(self, *args: Any, **kwargs: Any) -> None: ...

    def generate(self, ticker: str, evidence: list[Any]) -> dict[str, Any]:
        FakeModel.seen = evidence
        growth = next(e for e in evidence if "revenue_growth_pct" in e.text)
        passage = next(e for e in evidence if "Revenue increased 25%" in e.text)
        return {
            "rating": "positive",
            "confidence": 0.7,
            "summary": "Growth is strong.",
            "bull_case": [
                {"text": "Revenue grew 25% year over year.", "evidence_ids": [growth.id]},
                {
                    "text": "Filing says revenue rose 25% to $2.0 billion.",
                    "evidence_ids": [passage.id],
                },
                {"text": "Net margin was 80%.", "evidence_ids": [growth.id]},
            ],
            "bear_case": [{"text": "Unsupported assertion.", "evidence_ids": [9999]}],
            "risks": [],
        }


@pytest.fixture
def db_factory(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> Generator[sessionmaker[Session], None, None]:
    engine = create_engine(f"sqlite:///{tmp_path}/p.db", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(execution, "SessionLocal", factory)
    monkeypatch.setattr(execution, "ResearchTools", FakeTools)
    FakeTools.sec = FakeSec()
    yield factory
    engine.dispose()


def run(factory: sessionmaker[Session]) -> tuple[ResearchSession, dict[str, AgentArtifact]]:
    with factory() as db:
        session = create_research_session(db, CreateResearchSessionRequest(query="Analyze Acme"))
        execution.request_execution(db, session.id)
        session_id = session.id
    execution.execute_research(session_id)
    with factory() as db:
        done = db.get(ResearchSession, session_id)
        assert done is not None
        artifacts = {a.agent_name: a for a in db.scalars(select(AgentArtifact))}
        return done, artifacts


def test_agents_run_and_filing_passages_become_citable_evidence(
    db_factory: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(execution, "get_settings", lambda: Settings(anthropic_api_key="test-key"))
    monkeypatch.setattr(execution, "AnthropicReportModel", FakeModel)

    session, artifacts = run(db_factory)

    assert session.status == "completed"
    assert set(artifacts) == {
        "company_profile",
        "financial_analysis",
        "sec_filings",
        "filing_retrieval",
        "news",
        "sentiment",
        "investment_committee",
    }
    fin = artifacts["financial_analysis"].output
    assert (
        fin["revenue_growth_pct"] == 25.0
        and fin["free_cash_flow"] == 3e8
        and fin["net_margin_pct"] == 15.0
    )
    assert [h["fiscal_year_end"] for h in fin["history"]] == ["2023-12-31", "2024-12-31"]
    passages = artifacts["filing_retrieval"].output["passages"]
    assert {"business", "risks", "performance"} <= {p["theme"] for p in passages}
    assert (
        artifacts["filing_retrieval"].sources[0]["url"].startswith("https://www.sec.gov/Archives/")
    )

    report = artifacts["investment_committee"].output
    kept = [c["text"] for c in report["report"]["bull_case"]]
    assert "Revenue grew 25% year over year." in kept
    assert "Filing says revenue rose 25% to $2.0 billion." in kept  # number quoted from filing text
    assert "Net margin was 80%." not in kept  # 80% appears nowhere in the cited evidence
    reasons = {d["text"]: d["reason"] for d in report["dropped"]}
    assert reasons["Net margin was 80%."].startswith("number not in cited evidence")
    assert reasons["Unsupported assertion."] == "no valid evidence cited"
    assert report["grounding_rate"] == 0.5
    assert {e["id"] for e in report["evidence"]} <= {e.id for e in FakeModel.seen}


def test_a_failing_agent_is_reported_without_stopping_the_others(
    db_factory: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(execution, "get_settings", lambda: Settings(anthropic_api_key=""))
    FakeTools.sec.fail_financials = True

    session, artifacts = run(db_factory)

    assert session.status == "partial_failure"
    assert artifacts["financial_analysis"].status == "failed"
    assert artifacts["filing_retrieval"].status == "completed"
    assert "investment_committee" not in artifacts  # skipped without an API key
