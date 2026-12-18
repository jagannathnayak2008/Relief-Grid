"""CLI demo script to run one ReliefGrid multi-agent pipeline and print sanitised trace."""

import asyncio
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.agents.pipeline import run_agent_pipeline  # noqa: E402
from app.config import get_settings  # noqa: E402


async def main() -> None:
    settings = get_settings()
    print(f"Gemini configured: {settings.is_gemini_configured} | Model: {settings.gemini_model}")
    result = await run_agent_pipeline(
        scenario_id="scn-kestrel-flood-01",
        goal="Prepare a relief plan for the Lower Delta flood",
    )
    sanitised = {
        "run_id": result["run_id"],
        "status": result["status"],
        "degraded": result["degraded"],
        "message": result["message"],
        "weather": result["weather"],
        "review_rounds": result["review_rounds"],
        "verification": result["verification"],
        "trace": result["trace"],
    }
    print(json.dumps(sanitised, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
