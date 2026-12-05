import httpx
import pytest

from app.infrastructure.tools.models import ToolFailure
from app.infrastructure.tools.sec_edgar import FLOW_CONCEPTS, SecEdgarTool, annual_series


def fact(
    end: str,
    val: float,
    *,
    start: str | None,
    form: str = "10-K",
    fp: str = "FY",
    filed: str = "2025-02-01",
) -> dict:
    entry = {"end": end, "val": val, "form": form, "fp": fp, "filed": filed}
    if start:
        entry["start"] = start
    return entry


def test_annual_series_keeps_only_full_year_10k_values() -> None:
    facts = {
        "us-gaap": {
            "Revenues": {
                "units": {
                    "USD": [
                        fact("2023-12-31", 100.0, start="2023-01-01"),
                        fact("2024-12-31", 150.0, start="2024-01-01"),
                        fact("2024-06-30", 70.0, start="2024-04-01"),  # a quarter inside a 10-K
                        fact("2024-09-30", 90.0, start="2024-01-01", form="10-Q", fp="Q3"),
                    ]
                }
            }
        }
    }
    series = annual_series(facts, FLOW_CONCEPTS["revenue"])
    assert [(p["end"], p["value"]) for p in series] == [
        ("2023-12-31", 100.0),
        ("2024-12-31", 150.0),
    ]


def test_annual_series_prefers_the_latest_filed_restatement() -> None:
    facts = {
        "us-gaap": {
            "Revenues": {
                "units": {
                    "USD": [
                        fact("2023-12-31", 100.0, start="2023-01-01", filed="2024-02-01"),
                        fact("2023-12-31", 110.0, start="2023-01-01", filed="2025-02-01"),
                    ]
                }
            }
        }
    }
    assert annual_series(facts, ("Revenues",))[0]["value"] == 110.0


def test_annual_series_falls_back_to_the_next_concept_and_handles_instants() -> None:
    facts = {
        "us-gaap": {
            "RevenueFromContractWithCustomerExcludingAssessedTax": {
                "units": {"USD": [fact("2024-12-31", 5.0, start="2024-01-01")]}
            },
            "CashAndCashEquivalentsAtCarryingValue": {
                "units": {"USD": [fact("2024-12-31", 9.0, start=None)]}
            },
        }
    }
    assert annual_series(facts, FLOW_CONCEPTS["revenue"])[0]["value"] == 5.0
    assert (
        annual_series(facts, ("CashAndCashEquivalentsAtCarryingValue",), instant=True)[0]["value"]
        == 9.0
    )
    assert annual_series(facts, ("Nope",)) == []


def tool_with(handler) -> SecEdgarTool:  # type: ignore[no-untyped-def]
    tool = SecEdgarTool(timeout_seconds=5, user_agent="test-agent test@example.invalid")
    tool._client = httpx.Client(transport=httpx.MockTransport(handler))
    return tool


TICKERS = {"0": {"ticker": "ACME", "cik_str": 1234, "title": "Acme Corp"}}


def test_company_profile_and_filings_use_the_submissions_endpoint() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("company_tickers.json"):
            return httpx.Response(200, json=TICKERS)
        assert request.url.path == "/submissions/CIK0000001234.json"
        return httpx.Response(
            200,
            json={
                "name": "Acme Corp",
                "sicDescription": "Widgets",
                "exchanges": ["Nasdaq"],
                "fiscalYearEnd": "1231",
                "stateOfIncorporation": "DE",
                "website": "",
                "filings": {
                    "recent": {
                        "form": ["8-K", "10-K", "10-Q"],
                        "accessionNumber": ["0001-24-000001", "0001-24-000002", "0001-24-000003"],
                        "filingDate": ["2025-03-01", "2025-02-01", "2024-11-01"],
                        "primaryDocument": ["a.htm", "k.htm", "q.htm"],
                    }
                },
            },
        )

    tool = tool_with(handler)
    profile, sources = tool.company_profile("acme")
    assert (
        profile["legal_name"] == "Acme Corp"
        and profile["exchange"] == "Nasdaq"
        and profile["website"] is None
    )
    assert sources[0].publisher.startswith("U.S. Securities")
    filings, _ = tool.latest_filings("ACME")
    assert [f["form"] for f in filings] == ["10-K", "10-Q"]
    assert filings[0]["url"] == "https://www.sec.gov/Archives/edgar/data/1234/000124000002/k.htm"


def test_a_403_explains_the_user_agent_requirement() -> None:
    tool = tool_with(lambda request: httpx.Response(403))
    with pytest.raises(ToolFailure, match="RESEARCH_USER_AGENT"):
        tool.company_profile("ACME")


def test_unknown_ticker_is_a_tool_failure() -> None:
    tool = tool_with(lambda request: httpx.Response(200, json=TICKERS))
    with pytest.raises(ToolFailure, match="no issuer mapping"):
        tool.company_profile("ZZZZ")


def test_filing_download_only_accepts_sec_archive_urls() -> None:
    tool = tool_with(lambda request: httpx.Response(200, text="<html>ok</html>"))
    with pytest.raises(ToolFailure, match="non-SEC"):
        tool.filing_html("https://evil.example.com/a.htm")
    assert (
        tool.filing_html("https://www.sec.gov/Archives/edgar/data/1/2/k.htm") == "<html>ok</html>"
    )
