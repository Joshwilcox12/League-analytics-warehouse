"""Extract League of Legends match payloads from Riot API and load into Snowflake."""

import json
import time

from ingestion.config import PLATFORM_ROUTING, TRACKED_PLAYERS, get_riot_headers, get_snowflake_connection
from ingestion.riot_api import get_puuids, riot_get


def get_match_ids(
    client_puuids: list[tuple[str, str]],
    headers: dict[str, str],
    queue_id: str = "420",
    count: int = 100,
) -> dict[str, str]:
    """Fetch and deduplicate recent match IDs across all tracked players."""
    print("Fetching unique match IDs across tracked players...")
    all_match_ids: dict[str, str] = {}
    params = {"queue": queue_id, "start": "0", "count": str(count)}

    for puuid, platform in client_puuids:
        match_region = PLATFORM_ROUTING[platform]["match"]
        url = (
            f"https://{match_region}.api.riotgames.com"
            f"/lol/match/v5/matches/by-puuid/{puuid}/ids"
        )
        response = riot_get(url, headers=headers, params=params)
        for match_id in response.json():
            all_match_ids[match_id] = match_region

    print(f"Found {len(all_match_ids)} unique match IDs.")
    return all_match_ids


def filter_new_match_ids(
    cnx,
    all_match_ids: dict[str, str],
) -> list[tuple[str, str]]:
    """Return only match IDs not already stored in LEAGUE_ANALYTICS.RAW.RIOT_MATCHES."""
    if not all_match_ids:
        print("No match IDs to check.")
        return []

    candidate_rows = [(match_id,) for match_id in all_match_ids]
    with cnx.cursor() as cursor:
        cursor.execute(
            """
            CREATE OR REPLACE TEMPORARY TABLE TEMP_CANDIDATE_MATCH_IDS (
                match_id VARCHAR
            )
            """
        )
        cursor.executemany(
            "INSERT INTO TEMP_CANDIDATE_MATCH_IDS (match_id) VALUES (%s)",
            candidate_rows,
        )
        cursor.execute(
            """
            SELECT c.match_id
            FROM TEMP_CANDIDATE_MATCH_IDS c
            WHERE NOT EXISTS (
                SELECT 1
                FROM LEAGUE_ANALYTICS.RAW.RIOT_MATCHES rm
                WHERE rm.match_id = c.match_id
            )
            """
        )
        rows = cursor.fetchall()

    new_matches = [(match_id, all_match_ids[match_id]) for (match_id,) in rows]
    print(f"New matches to download: {len(new_matches)}")
    return new_matches


def download_matches(
    match_ids: list[tuple[str, str]],
    headers: dict[str, str],
    sleep_seconds: float = 1.3,
) -> list[tuple[dict, str]]:
    """Download full match JSON payloads for each new match ID."""
    match_data: list[tuple[dict, str]] = []
    for match_id, match_region in match_ids:
        url = f"https://{match_region}.api.riotgames.com/lol/match/v5/matches/{match_id}"
        response = riot_get(url, headers=headers)
        match_data.append((response.json(), match_id))
        if sleep_seconds > 0:
            time.sleep(sleep_seconds)
    return match_data


def upload_matches_to_snowflake(
    cnx,
    match_data: list[tuple[dict, str]],
) -> int:
    """Idempotently load raw match payloads into Snowflake RAW.RIOT_MATCHES via MERGE."""
    if not match_data:
        print("No new matches to upload.")
        return 0

    rows_to_stage = []
    for idx, (match_payload, match_id) in enumerate(match_data, start=1):
        print(f"Staging match {match_id} ({idx}/{len(match_data)})")
        rows_to_stage.append((match_id, json.dumps(match_payload)))

    with cnx.cursor() as cursor:
        cursor.execute(
            """
            CREATE OR REPLACE TEMPORARY TABLE TEMP_RIOT_MATCHES (
                match_id VARCHAR,
                payload VARCHAR
            )
            """
        )
        cursor.executemany(
            "INSERT INTO TEMP_RIOT_MATCHES (match_id, payload) VALUES (%s, %s)",
            rows_to_stage,
        )
        cursor.execute(
            """
            MERGE INTO LEAGUE_ANALYTICS.RAW.RIOT_MATCHES AS target
            USING (
                SELECT
                    match_id,
                    CURRENT_TIMESTAMP() AS loaded_at,
                    PARSE_JSON(payload) AS payload
                FROM TEMP_RIOT_MATCHES
            ) AS source
            ON target.match_id = source.match_id
            WHEN NOT MATCHED THEN
                INSERT (match_id, loaded_at, payload)
                VALUES (source.match_id, source.loaded_at, source.payload)
            """
        )

    cnx.commit()
    print(f"Merged {len(rows_to_stage)} matches into RAW.RIOT_MATCHES.")
    return len(rows_to_stage)


def run_match_ingestion(
    cnx,
    client_puuids: list[tuple[str, str]],
    headers: dict[str, str],
) -> int:
    """Run the end-to-end match extraction and Snowflake load workflow."""
    candidate_ids = get_match_ids(client_puuids, headers=headers)
    new_matches = filter_new_match_ids(cnx, candidate_ids)
    match_data = download_matches(new_matches, headers=headers)
    return upload_matches_to_snowflake(cnx, match_data)


if __name__ == "__main__":
    riot_headers = get_riot_headers()
    puuids = get_puuids(TRACKED_PLAYERS, headers=riot_headers)
    with get_snowflake_connection() as connection:
        run_match_ingestion(connection, puuids, headers=riot_headers)
