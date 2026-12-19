import requests
import json
import os
from dotenv import load_dotenv
from riot_get_match_info_v3 import player,get_puuid
import snowflake.connector
import time


load_dotenv(override=True)
#first connect to snowflake database raw table
try:
    cnx = snowflake.connector.connect(
        user=os.getenv("SNOWFLAKE_USER"),
        password=os.getenv("SNOWFLAKE_PASSWORD"),
        account=os.getenv("SNOWFLAKE_ACCOUNT"),
        warehouse=os.getenv("SNOWFLAKE_WAREHOUSE"),
        database=os.getenv("SNOWFLAKE_DATABASE"),
        schema=os.getenv("SNOWFLAKE_SCHEMA"),
        authenticator="username_password_mfa",
        client_request_mfa_token=True
        )

except snowflake.connector.errors.DatabaseError as e:
    if e.errno == 394508:
        totp = input("Enter Snowflake MFA code: ")
        cnx = snowflake.connector.connect(
                user=os.getenv("SNOWFLAKE_USER"),
                password=os.getenv("SNOWFLAKE_PASSWORD"),
                account=os.getenv("SNOWFLAKE_ACCOUNT"),
                warehouse=os.getenv("SNOWFLAKE_WAREHOUSE"),
                database=os.getenv("SNOWFLAKE_DATABASE"),
                schema=os.getenv("SNOWFLAKE_SCHEMA"),
                authenticator="username_password_mfa",
                passcode=totp,
                client_request_mfa_token=True
            )
        print("Connected")
    else:
        raise
print("Connected to Snowflake")




#get api key and set global variable

riot_api_key = os.getenv("RIOT_API_KEY")
print("API key loaded:", bool(riot_api_key))
headers = {"X-Riot-Token": riot_api_key}






def get_player_rank(puuid):
    all_rank = []
    keys = ["puuid","tier", "rank", "leaguePoints", "queueType"]
    for id in puuid:
        url = f"https://na1.api.riotgames.com/lol/league/v4/entries/by-puuid/{id}"
        response = requests.get(url,headers=headers,timeout=30)
        response.raise_for_status()
        rank_data = response.json()
       
        for entry in rank_data:
            if entry["queueType"] == "RANKED_SOLO_5x5":
                rank = {key: entry[key] for key in keys}
                all_rank.append(rank)
    return all_rank


def upload_rank_data_to_snowflake(rank_data):
    cursor = cnx.cursor()
    total_list = []       
    for i, rank in enumerate(rank_data,start =1):
         print(f"uploading {rank["puuid"]}, {i} out of  {len(rank_data)}")
         payload = json.dumps(rank)
         values = (rank["puuid"], payload)
         total_list.append(values)



    cursor.execute("""
        CREATE TEMPORARY TABLE TEMP_RIOT_RANKS (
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

client_puuids = get_puuid(player)

all_ranks = get_player_rank(client_puuids)

def rank_data_upload(ranks):
    upload_rank_data_to_snowflake(all_ranks)

if __name__ == "__main__":
     upload_rank_data_to_snowflake(all_ranks)
