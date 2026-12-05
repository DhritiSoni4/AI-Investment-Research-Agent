# Architecture notes

## Bounded contexts

- `research`: sessions, plans, events, reports, and agent orchestration
- `companies`: company identity, profile, and market metadata
- `intelligence`: news, SEC filings, source provenance, and memory retrieval
- `portfolio`: saved holdings and alerts

The API is versioned under `/api/v1`. Agent execution will expose durable events, allowing the web client to stream task progress without revealing private model reasoning.

## Design principles

1. Agents produce structured artifacts, not unbounded text.
2. External facts must retain a source, timestamp, and tool provenance.
3. Long-running research is asynchronous and resumable.
4. Recommendation output is decision support, not investment advice.

## Research pipeline

Six specialist agents run in order and share a context dict: company profile (SEC submissions), financial analysis (XBRL companyfacts, annual series with YoY), SEC filings list, 10-K retrieval, news, and headline sentiment. Each writes a source-attributed artifact and emits an SSE event. The committee step then builds a numbered evidence list from the artifacts, asks Claude for cited claims via forced tool use, and runs the deterministic verifier before storing the report and its `grounding_rate`.

## Retrieval

The 10-K is chunked by item heading and ranked with BM25 per theme (business, risks, performance). Passages carry the filing URL as their source. Embeddings were left out on purpose: the evidence list must stay small and auditable, and BM25 is enough for section-structured filings.
