from datetime import date
from typing import Any

import httpx

from app.infrastructure.tools.models import ToolFailure, ToolSource

# XBRL concepts tried in order; companies tag the same idea with different us-gaap names.
FLOW_CONCEPTS: dict[str, tuple[str, ...]] = {
    "revenue": (
        "Revenues",
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "RevenueFromContractWithCustomerIncludingAssessedTax",
        "SalesRevenueNet",
    ),
    "gross_profit": ("GrossProfit",),
    "operating_income": ("OperatingIncomeLoss",),
    "net_income": ("NetIncomeLoss", "ProfitLoss"),
    "operating_cash_flow": ("NetCashProvidedByUsedInOperatingActivities",),
    "capital_expenditure": (
        "PaymentsToAcquirePropertyPlantAndEquipment",
        "PaymentsToAcquireProductiveAssets",
    ),
}
INSTANT_CONCEPTS: dict[str, tuple[str, ...]] = {
    "cash": ("CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsAndShortTermInvestments"),
    "total_assets": ("Assets",),
    "total_liabilities": ("Liabilities",),
}
_MAX_FILING_BYTES = 6_000_000


def annual_series(
    facts: dict[str, Any], concepts: tuple[str, ...], *, instant: bool = False, years: int = 4
) -> list[dict[str, Any]]:
    """Latest fiscal-year values (USD) for the first concept that has 10-K data.

    ``facts`` is the ``facts`` object of an SEC ``companyfacts`` response. Flow concepts must
    cover about a year (so quarterly figures inside a 10-K are ignored); when a period was
    restated the most recently filed value wins. Returns oldest-first dicts ``{end, value}``.
    """
    us_gaap = facts.get("us-gaap", {})
    for concept in concepts:
        entries = us_gaap.get(concept, {}).get("units", {}).get("USD", [])
        by_end: dict[str, dict[str, Any]] = {}
        for entry in entries:
            if entry.get("form") != "10-K" or entry.get("fp") != "FY":
                continue
            end = entry.get("end")
            if not end:
                continue
            if not instant:
                start = entry.get("start")
                if not start:
                    continue
                days = (date.fromisoformat(end) - date.fromisoformat(start)).days
                if not 350 <= days <= 380:
                    continue
            current = by_end.get(end)
            if current is None or entry.get("filed", "") >= current.get("filed", ""):
                by_end[end] = entry
        if by_end:
            ordered = sorted(by_end.values(), key=lambda item: item["end"])[-years:]
            return [{"end": item["end"], "value": float(item["val"])} for item in ordered]
    return []


class SecEdgarTool:
    """Read filings, company facts and filing text from SEC EDGAR (official, no API key).

    SEC requires an accountable User-Agent with contact details; requests without one are
    rejected with HTTP 403, so callers must configure ``RESEARCH_USER_AGENT``.
    """

    publisher = "U.S. Securities and Exchange Commission"

    def __init__(self, timeout_seconds: float, user_agent: str) -> None:
        self._client = httpx.Client(
            timeout=timeout_seconds,
            headers={"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate"},
            follow_redirects=True,
        )
        self._issuers: dict[str, dict[str, Any]] = {}

    def close(self) -> None:
        self._client.close()

    # ---- identity -----------------------------------------------------------------------
    def _issuer(self, ticker: str) -> dict[str, Any]:
        key = ticker.upper()
        if key in self._issuers:
            return self._issuers[key]
        try:
            response = self._client.get("https://www.sec.gov/files/company_tickers.json")
            response.raise_for_status()
            records = response.json().values()
        except (httpx.HTTPError, ValueError) as error:
            raise ToolFailure(_unavailable(error, "SEC EDGAR issuer lookup")) from error
        found = next((item for item in records if item.get("ticker", "").upper() == key), None)
        if found is None:
            raise ToolFailure(f"SEC EDGAR has no issuer mapping for {ticker}")
        record: dict[str, Any] = found
        self._issuers[key] = record
        return record

    def _cik(self, ticker: str) -> str:
        return str(self._issuer(ticker)["cik_str"]).zfill(10)

    def _get_json(self, url: str, what: str) -> dict[str, Any]:
        try:
            response = self._client.get(url)
            response.raise_for_status()
            payload: dict[str, Any] = response.json()
            return payload
        except (httpx.HTTPError, ValueError) as error:
            raise ToolFailure(_unavailable(error, what)) from error

    # ---- profile ------------------------------------------------------------------------
    def company_profile(self, ticker: str) -> tuple[dict[str, Any], list[ToolSource]]:
        cik = self._cik(ticker)
        url = f"https://data.sec.gov/submissions/CIK{cik}.json"
        data = self._get_json(url, "SEC EDGAR company profile")
        exchanges = [e for e in data.get("exchanges", []) if e]
        profile = {
            "legal_name": data.get("name"),
            "sic_description": data.get("sicDescription"),
            "exchange": exchanges[0] if exchanges else None,
            "fiscal_year_end": data.get("fiscalYearEnd"),
            "state_of_incorporation": data.get("stateOfIncorporation"),
            "website": data.get("website") or None,
            "category": data.get("category") or None,
        }
        return profile, [
            ToolSource(title="SEC EDGAR company profile", url=url, publisher=self.publisher)
        ]

    # ---- financials ---------------------------------------------------------------------
    def annual_financials(self, ticker: str) -> tuple[dict[str, Any], list[ToolSource]]:
        cik = self._cik(ticker)
        url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
        facts = self._get_json(url, "SEC EDGAR financial statements").get("facts", {})
        series = {
            name: annual_series(facts, concepts) for name, concepts in FLOW_CONCEPTS.items()
        } | {
            name: annual_series(facts, concepts, instant=True)
            for name, concepts in INSTANT_CONCEPTS.items()
        }
        if not series["revenue"] and not series["net_income"]:
            raise ToolFailure(f"No annual XBRL financial data was found for {ticker}")
        source = ToolSource(title="SEC EDGAR XBRL company facts", url=url, publisher=self.publisher)
        return series, [source]

    # ---- filings ------------------------------------------------------------------------
    def latest_filings(self, ticker: str) -> tuple[list[dict[str, Any]], list[ToolSource]]:
        cik = self._cik(ticker)
        url = f"https://data.sec.gov/submissions/CIK{cik}.json"
        recent = self._get_json(url, "SEC EDGAR filing search").get("filings", {}).get("recent", {})
        filings: list[dict[str, Any]] = []
        for form, accession, filed, document in zip(
            recent.get("form", []),
            recent.get("accessionNumber", []),
            recent.get("filingDate", []),
            recent.get("primaryDocument", []),
            strict=False,
        ):
            if form not in {"10-K", "10-Q"}:
                continue
            compact = accession.replace("-", "")
            filing_url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{compact}/{document}"
            filings.append(
                {"form": form, "accession": accession, "filing_date": filed, "url": filing_url}
            )
            if len(filings) == 4:
                break
        return filings, [ToolSource(title="SEC EDGAR filings", url=url, publisher=self.publisher)]

    def filing_html(self, url: str) -> str:
        """Download a filing document (size-capped). Only sec.gov archive URLs are accepted."""
        if not url.startswith("https://www.sec.gov/Archives/edgar/data/"):
            raise ToolFailure("Refusing to fetch a non-SEC filing URL")
        try:
            with self._client.stream("GET", url) as response:
                response.raise_for_status()
                chunks: list[bytes] = []
                size = 0
                for chunk in response.iter_bytes():
                    size += len(chunk)
                    if size > _MAX_FILING_BYTES:
                        break
                    chunks.append(chunk)
        except httpx.HTTPError as error:
            raise ToolFailure(_unavailable(error, "SEC EDGAR filing download")) from error
        return b"".join(chunks).decode("utf-8", errors="replace")


def _unavailable(error: Exception, what: str) -> str:
    if isinstance(error, httpx.HTTPStatusError) and error.response.status_code == 403:
        return f"{what} was refused (HTTP 403): set RESEARCH_USER_AGENT to include contact details"
    return f"{what} is unavailable"
