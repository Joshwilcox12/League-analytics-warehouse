"""Extract periodic League of Legends player rank snapshots and load into Snowflake."""

import json

from ingestion.config import TRACKED_PLAYERS, get_riot_headers, get_snowflake_connection
from ingestion.riot_api import get_puuids, riot_get

RANK_FIELDS = ("puuid", "tier", "rank", "leaguePoints", "queueType")


def get_player_ranks(
    client_puuids: list[tuple[str, str]],
    headers: dict[str, str],
    queue_type: str = "RANKED_SOLO_5x5",
) -> list[dict]:
    """Fetch current ranked entries for tracked players filtered to a target queue."""
    all_ranks: list[dict] = []
    for player_puuid, platform in client_puuids:
        url = (
            f"https://{platform}.api.riotgames.com"
            f"/lol/league/v4/entries/by-puuid/{player_puuid}"
        )
        response = riot_get(url, headers=headers)
        for entry in response.json():
            if entry.get("queueType") == queue_type:
                all_ranks.append({key: entry[key] for key in RANK_FIELDS})
    return all_ranks


def upload_ranks_to_snowflake(cnx, rank_data: list[dict]) -> int:
    """Append point-in-time rank snapshots to Snowflake RAW.RIOT_RANKS."""
    if not rank_data:
        print("No rank data to upload.")
        return 0

    rows_to_stage = []
    for idx, rank in enumerate(rank_data, start=1):
        print(f"Staging rank snapshot {idx}/{len(rank_data)}")
        rows_to_stage.append((rank["puuid"], json.dumps(rank)))

    with cnx.cursor() as cursor:
        cursor.execute(
            """
            CREATE OR REPLACE TEMPORARY TABLE TEMP_RIOT_RANKS (
                puuid VARCHAR,
                payload VARCHAR
            )
            """
        )
        cursor.executemany(
            "INSERT INTO TEMP_RIOT_RANKS (puuid, payload) VALUES (%s, %s)",
            rows_to_stage,
        )
        cursor.execute(
            """
            INSERT INTO LEAGUE_ANALYTICS.RAW.RIOT_RANKS
                (puuid, loaded_at, payload)
            SELECT
                puuid,
                CURRENT_TIMESTAMP(),
                PARSE_JSON(payload)
            FROM TEMP_RIOT_RANKS
            """
        )

    cnx.commit()
    print(f"Uploaded {len(rows_to_stage)} rank snapshots to RAW.RIOT_RANKS.")
    return len(rows_to_stage)


def run_rank_ingestion(
    cnx,
    client_puuids: list[tuple[str, str]],
    headers: dict[str, str],
) -> int:
    """Run the end-to-end rank snapshot extraction and Snowflake load workflow."""
    ranks = get_player_ranks(client_puuids, headers=headers)
    return upload_ranks_to_snowflake(cnx, ranks)


if __name__ == "__main__":
    riot_headers = get_riot_headers()
    puuids = get_puuids(TRACKED_PLAYERS, headers=riot_headers)
    with get_snowflake_connection() as connection:
        run_rank_ingestion(connection, puuids, headers=riot_headers)
