"""Unit tests for the Riot Games API ingestion pipeline."""

import unittest
from unittest.mock import MagicMock, patch

from ingestion.match_ingestion import (
    download_matches,
    filter_new_match_ids,
    get_match_ids,
    upload_matches_to_snowflake,
)
from ingestion.rank_ingestion import get_player_ranks, upload_ranks_to_snowflake
from ingestion.riot_api import get_puuids, riot_get


def _mock_response(status_code=200, json_data=None, headers=None):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_data if json_data is not None else {}
    resp.headers = headers or {}
    resp.raise_for_status = MagicMock()
    return resp


class TestRiotApi(unittest.TestCase):
    @patch("ingestion.riot_api.time.sleep")
    @patch("ingestion.riot_api.requests.get")
    def test_riot_get_retries_on_429(self, mock_get, mock_sleep):
        rate_limited = _mock_response(status_code=429, headers={"Retry-After": "2"})
        success = _mock_response(status_code=200, json_data={"ok": True})
        mock_get.side_effect = [rate_limited, success]

        resp = riot_get("https://example.com/api", headers={"X-Riot-Token": "test"})

        self.assertEqual(resp.json(), {"ok": True})
        mock_sleep.assert_called_once_with(2)
        self.assertEqual(mock_get.call_count, 2)

    @patch("ingestion.riot_api.riot_get")
    def test_get_puuids_routes_by_platform(self, mock_riot_get):
        mock_riot_get.side_effect = [
            _mock_response(json_data={"puuid": "puuid-na"}),
            _mock_response(json_data={"puuid": "puuid-tw"}),
        ]
        players = [("Alice", "NA1", "na1"), ("Bob", "1234", "tw2")]

        result = get_puuids(players, headers={"X-Riot-Token": "test"})

        self.assertEqual(result, [("puuid-na", "na1"), ("puuid-tw", "tw2")])
        first_url = mock_riot_get.call_args_list[0].args[0]
        second_url = mock_riot_get.call_args_list[1].args[0]
        self.assertIn("https://americas.api.riotgames.com/", first_url)
        self.assertIn("https://asia.api.riotgames.com/", second_url)


class TestMatchIngestion(unittest.TestCase):
    @patch("ingestion.match_ingestion.riot_get")
    def test_get_match_ids_deduplicates_across_players_and_routes_regions(self, mock_riot_get):
        mock_riot_get.side_effect = [
            _mock_response(json_data=["NA1_1", "NA1_2"]),
            _mock_response(json_data=["NA1_2", "NA1_3"]),
            _mock_response(json_data=["TW2_9"]),
        ]
        puuids = [("p1", "na1"), ("p2", "na1"), ("p3", "tw2")]

        result = get_match_ids(puuids, headers={"X-Riot-Token": "test"})

        self.assertEqual(
            result,
            {
                "NA1_1": "americas",
                "NA1_2": "americas",
                "NA1_3": "americas",
                "TW2_9": "sea",
            },
        )

    def test_filter_new_match_ids_handles_empty_input(self):
        cnx = MagicMock()
        self.assertEqual(filter_new_match_ids(cnx, {}), [])
        cnx.cursor.assert_not_called()

    def test_upload_matches_handles_empty_input(self):
        cnx = MagicMock()
        self.assertEqual(upload_matches_to_snowflake(cnx, []), 0)
        cnx.cursor.assert_not_called()

    def test_upload_matches_executes_idempotent_merge(self):
        cnx = MagicMock()
        cursor = cnx.cursor.return_value.__enter__.return_value
        payload = {"metadata": {"matchId": "NA1_1"}}

        count = upload_matches_to_snowflake(cnx, [(payload, "NA1_1")])

        self.assertEqual(count, 1)
        executed_sql = " ".join(call.args[0] for call in cursor.execute.call_args_list)
        self.assertIn("MERGE INTO LEAGUE_ANALYTICS.RAW.RIOT_MATCHES", executed_sql)
        cnx.commit.assert_called_once()

    @patch("ingestion.match_ingestion.riot_get")
    def test_download_matches_uses_region_routing(self, mock_riot_get):
        mock_riot_get.return_value = _mock_response(json_data={"info": {}})
        result = download_matches([("TW2_9", "sea")], headers={"X-Riot-Token": "test"}, sleep_seconds=0)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0][1], "TW2_9")
        self.assertIn("https://sea.api.riotgames.com/", mock_riot_get.call_args.args[0])


class TestRankIngestion(unittest.TestCase):
    @patch("ingestion.rank_ingestion.riot_get")
    def test_get_player_ranks_filters_to_ranked_solo(self, mock_riot_get):
        mock_riot_get.return_value = _mock_response(
            json_data=[
                {
                    "puuid": "p1",
                    "tier": "EMERALD",
                    "rank": "IV",
                    "leaguePoints": 34,
                    "queueType": "RANKED_SOLO_5x5",
                    "wins": 100,
                },
                {
                    "puuid": "p1",
                    "tier": "GOLD",
                    "rank": "II",
                    "leaguePoints": 50,
                    "queueType": "RANKED_FLEX_SR",
                },
            ]
        )

        ranks = get_player_ranks([("p1", "na1")], headers={"X-Riot-Token": "test"})

        self.assertEqual(len(ranks), 1)
        self.assertEqual(ranks[0]["tier"], "EMERALD")
        self.assertEqual(ranks[0]["queueType"], "RANKED_SOLO_5x5")
        self.assertNotIn("wins", ranks[0])

    def test_upload_ranks_handles_empty_input(self):
        cnx = MagicMock()
        self.assertEqual(upload_ranks_to_snowflake(cnx, []), 0)
        cnx.cursor.assert_not_called()


if __name__ == "__main__":
    unittest.main()
