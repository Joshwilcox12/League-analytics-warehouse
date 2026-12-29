"""Riot Games API HTTP helpers with rate-limit retry handling and PUUID lookup."""

import time
import requests

from ingestion.config import PLATFORM_ROUTING


def riot_get(
    url: str,
    headers: dict[str, str],
    params: dict | None = None,
    max_retries: int = 3,
    timeout: int = 30,
) -> requests.Response:
    """Perform a GET request against the Riot API with HTTP 429 retry handling."""
    response = None
    for _ in range(max_retries):
        response = requests.get(url, headers=headers, params=params, timeout=timeout)
        if response.status_code == 429:
            retry_after = int(response.headers.get("Retry-After", 5))
            print(f"Rate limited on {url}, sleeping {retry_after}s...")
            time.sleep(retry_after)
            continue
        response.raise_for_status()
        return response

    assert response is not None
    response.raise_for_status()
    return response


def get_puuids(
    players: list[tuple[str, str, str]],
    headers: dict[str, str],
) -> list[tuple[str, str]]:
    """Resolve Riot IDs (game_name, tag_line, platform) to (puuid, platform) tuples."""
    all_puuids: list[tuple[str, str]] = []
    for game_name, tag_line, platform in players:
        if platform not in PLATFORM_ROUTING:
            raise ValueError(f"Unsupported platform '{platform}'.")
        account_region = PLATFORM_ROUTING[platform]["account"]
        url = (
            f"https://{account_region}.api.riotgames.com"
            f"/riot/account/v1/accounts/by-riot-id/{game_name}/{tag_line}"
        )
        response = riot_get(url, headers=headers)
        puuid = response.json()["puuid"]
        all_puuids.append((puuid, platform))

    print(f"Resolved {len(all_puuids)} player PUUIDs.")
    return all_puuids
