from app.services.filing_rag import Bm25Index, chunk_filing, html_to_text, retrieve_passages

RISK = (
    "Competition in our industry is intense and our competitors may introduce products that "
    "adversely affect demand. Supply chain disruptions and regulation could harm our results. "
) * 4
BUSINESS = (
    "We design and sell widgets and related services to enterprise customers across several "
    "segments and markets, with products ranging from entry level to premium offerings. "
) * 4
MDNA = (
    "Revenue increased 18% to $4.2 billion compared to the prior fiscal year, primarily due to "
    "growth in demand from existing customers and new product launches. "
) * 4
HTML = f"""
<html><head><title>x</title><style>.a{{}}</style></head><body>
<ix:header>hidden xbrl metadata</ix:header>
<div>Item 1. Business</div><p>{BUSINESS}</p>
<div>Item 1A. Risk Factors</div><p>{RISK}</p>
<div>Item 7. Management's Discussion and Analysis</div><p>{MDNA}</p>
<script>var secret = 1;</script>
</body></html>
"""


def test_html_to_text_drops_scripts_styles_and_hidden_header() -> None:
    text = html_to_text(HTML)
    assert "secret" not in text and "hidden xbrl" not in text and ".a{" not in text
    assert "Item 1A. Risk Factors" in text


def test_chunks_are_tagged_with_their_10k_item() -> None:
    chunks = chunk_filing(html_to_text(HTML))
    sections = {c.section for c in chunks}
    assert {"1", "1A", "7"} <= sections
    assert all(len(c.text) <= 1500 for c in chunks)


def test_table_of_contents_blocks_are_dropped() -> None:
    toc = "\n".join(f"Item {n}. Something page {n}" for n in (1, 2, 3, 4, 5, 6))
    assert chunk_filing(toc + "\n" + "x" * 10) == []


def test_bm25_ranks_the_relevant_chunk_first_and_honours_section_filters() -> None:
    chunks = chunk_filing(html_to_text(HTML))
    index = Bm25Index(chunks)
    top = index.search("competition supply chain regulation", k=1)[0][1]
    assert top.section == "1A"
    only_business = index.search(
        "competition supply chain regulation", k=3, sections=frozenset({"1"})
    )
    assert all(c.section == "1" for _, c in only_business)
    assert index.search("zzzunmatched", k=3) == []


def test_retrieve_passages_covers_themes_dedupes_and_truncates() -> None:
    chunks = chunk_filing(html_to_text(HTML))
    passages = retrieve_passages(chunks, per_theme=2, max_chars=300)
    themes = {p["theme"] for p in passages}
    assert {"business", "risks", "performance"} <= themes
    ids = [p["chunk_id"] for p in passages]
    assert len(ids) == len(set(ids))
    assert all(len(p["text"]) <= 301 for p in passages)
    assert any(
        "Revenue increased 18%" in p["text"] for p in passages if p["theme"] == "performance"
    )
