"""Quick live smoke test against the two zero-auth UK statutory APIs (FSA FHRS + The Gazette).

Run with:
    .venv\\Scripts\\python.exe scripts\\smoke_live_apis.py
"""

import asyncio
import json

from uk_smb_risk_mcp.clients import FhrsClient, GazetteClient
from uk_smb_risk_mcp.service import UkSmbRiskService


async def main() -> None:
    svc = UkSmbRiskService(fhrs_client=FhrsClient(), gazette_client=GazetteClient())
    try:
        print("=== 1. Live FSA FHRS Low-Hygiene Trigger Scan (Manchester, max_rating=1, limit=3) ===")
        hygiene = await svc.scan_hygiene_compliance_triggers(
            location_query="Manchester",
            max_rating=1,
            days_back=365,
            enrich_companies_house=False,
            limit=3,
        )
        print(json.dumps(hygiene.model_dump(), indent=2))

        print("\n=== 2. Live Gazette Corporate Insolvency Scan (last 14 days, limit=3) ===")
        distressed = await svc.scan_distressed_smbs(
            days_back=14,
            notice_type="all_corporate",
            limit=3,
        )
        print(json.dumps(distressed.model_dump(), indent=2))
    finally:
        await svc.aclose()


if __name__ == "__main__":
    asyncio.run(main())
