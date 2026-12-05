"""Run one real research session and save it as the frontend's recorded sample.

Usage (from backend/, with RESEARCH_USER_AGENT and ANTHROPIC_API_KEY in backend/.env):

    python scripts/capture_sample.py "Apple"

Uses a throwaway SQLite database, so your dev data is untouched. Writes
frontend/features/research/sample.json.
"""

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/capture.db"

from app.core.config import get_settings  # noqa: E402
from app.infrastructure.database import Base, SessionLocal, engine  # noqa: E402
from app.schemas.research import CreateResearchSessionRequest, ResearchSessionDetail  # noqa: E402
from app.services.research_execution import execute_research, request_execution  # noqa: E402
from app.services.research_sessions import create_research_session, get_research_session  # noqa: E402


def main(query: str) -> None:
    settings = get_settings()
    if not settings.anthropic_api_key:
        sys.exit("ANTHROPIC_API_KEY is not set: the sample needs a committee report.")
    if "alphaagent.local" in settings.research_user_agent:
        sys.exit("Set RESEARCH_USER_AGENT in backend/.env (SEC requires contact details).")
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        session = create_research_session(db, CreateResearchSessionRequest(query=query))
        request_execution(db, session.id)
        session_id = session.id
    execute_research(session_id)
    with SessionLocal() as db:
        detail = ResearchSessionDetail.model_validate(get_research_session(db, session_id))
    data = detail.model_dump(mode="json")
    kinds = {a["agent_name"] for a in data["artifacts"]}
    out = ROOT / "frontend" / "features" / "research" / "sample.json"
    out.write_text(json.dumps(data, indent=2) + "\n")
    print(f"status={data['status']} artifacts={sorted(kinds)} -> {out}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "Apple")
