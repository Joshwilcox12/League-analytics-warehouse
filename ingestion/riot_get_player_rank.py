import requests
import json
from riot_get_match_info_v3 import player, get_puuid, cnx, headers


def get_player_rank(puuid):
    all_rank = []
    keys = ["puuid","tier", "rank", "leaguePoints", "queueType"]
    for player_puuid, platform in puuid:
        url = f"https://{platform}.api.riotgames.com/lol/league/v4/entries/by-puuid/{player_puuid}"
        response = requests.get(url,headers=headers,timeout=30)
        response.raise_for_status()
        rank_data = response.json()
       
        for entry in rank_data:
            if entry["queueType"] == "RANKED_SOLO_5x5":
                rank = {key: entry[key] for key in keys}
                all_rank.append(rank)
    return all_rank


def upload_rank_data_to_snowflake(rank_data):
    if not rank_data:
        print("No rank data to upload.")
        return
    total_list = []       
    for i, rank in enumerate(rank_data,start =1):
         print(f"uploading {i} out of  {len(rank_data)}")
         payload = json.dumps(rank)
         values = (rank["puuid"], payload)
         total_list.append(values)



    with cnx.cursor() as cursor:
        cursor.execute("""
            CREATE OR REPLACE TEMPORARY TABLE TEMP_RIOT_RANKS (
                puuid VARCHAR,
                payload VARCHAR
            
            )

        """)

        cursor.executemany("""
                    INSERT INTO TEMP_RIOT_RANKS
                        (puuid, payload)
                    VALUES (%s, %s)
                """, total_list)

        
        cursor.execute("""
                    INSERT INTO LEAGUE_ANALYTICS.RAW.RIOT_RANKS
                        (puuid, loaded_at, payload)
                    SELECT
                        puuid,
                        CURRENT_TIMESTAMP(),
                        PARSE_JSON(payload)
                    FROM TEMP_RIOT_RANKS
                """)


    cnx.commit()





def rank_data_upload(client_puuids):
    all_ranks = get_player_rank(client_puuids)
    upload_rank_data_to_snowflake(all_ranks)

if __name__ == "__main__":
    client_puuids = get_puuid(player)
    rank_data_upload(client_puuids)
