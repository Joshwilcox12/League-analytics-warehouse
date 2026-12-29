"""Entry point coordinating Riot Games match and rank ingestion into Snowflake."""

import sys
from pathlib import Path

# Support running directly via `python ingestion/main.py` as well as `python -m ingestion.main`.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ingestion.config import TRACKED_PLAYERS, get_riot_headers, get_snowflake_connection
from ingestion.match_ingestion import run_match_ingestion
from ingestion.rank_ingestion import run_rank_ingestion
from ingestion.riot_api import get_puuids


def main() -> None:
    headers = get_riot_headers()
    client_puuids = get_puuids(TRACKED_PLAYERS, headers=headers)

    with get_snowflake_connection() as cnx:
        run_match_ingestion(cnx, client_puuids, headers=headers)
        run_rank_ingestion(cnx, client_puuids, headers=headers)


if __name__ == "__main__":
    main()
