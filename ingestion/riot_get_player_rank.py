import requests
import json
import os
from dotenv import load_dotenv
import snowflake.connector
import time


load_dotenv(override=True)
# #first connect to snowflake database raw table
# try:
#     cnx = snowflake.connector.connect(
#         user=os.getenv("SNOWFLAKE_USER"),
#         password=os.getenv("SNOWFLAKE_PASSWORD"),
#         account=os.getenv("SNOWFLAKE_ACCOUNT"),
#         warehouse=os.getenv("SNOWFLAKE_WAREHOUSE"),
#         database=os.getenv("SNOWFLAKE_DATABASE"),
#         schema=os.getenv("SNOWFLAKE_SCHEMA"),
#         authenticator="username_password_mfa",
#         client_request_mfa_token=True
#         )

# except snowflake.connector.errors.DatabaseError as e:
#     if e.errno == 394508:
#         totp = input("Enter Snowflake MFA code: ")
#         cnx = snowflake.connector.connect(
#                 user=os.getenv("SNOWFLAKE_USER"),
#                 password=os.getenv("SNOWFLAKE_PASSWORD"),
#                 account=os.getenv("SNOWFLAKE_ACCOUNT"),
#                 warehouse=os.getenv("SNOWFLAKE_WAREHOUSE"),
#                 database=os.getenv("SNOWFLAKE_DATABASE"),
#                 schema=os.getenv("SNOWFLAKE_SCHEMA"),
#                 authenticator="username_password_mfa",
#                 passcode=totp,
#                 client_request_mfa_token=True
#             )
#         print("Connected")
#     else:
#         raise
# print("Connected to Snowflake")


#get api key and set global variable

riot_api_key = os.getenv("RIOT_API_KEY")
print("API key loaded:", bool(riot_api_key))
headers = {"X-Riot-Token": riot_api_key}

#client game name/tag
player = [("stonedfly","1998"),
           ("masterspacewater","NA1"),
           ("blackythunder", "NA1"),
               ("mood swings", "9236"),
               ("ohwillybilly", "NA1"),
               ("21 Drew", "TTV"),
               ("kuronin", "NA1"),
               ("meeku", "zed"),
               ("PickleRichard","CLOWN"),
               ("Vintram", "Vinny")]




def get_puuid(player):
    
    all_puuid = []
    for game_name, tag_line in player:
        url = f"https://americas.api.riotgames.com/riot/account/v1/accounts/by-riot-id/{game_name}/{tag_line}"

        response = requests.get(url,headers=headers,timeout=30)
        response.raise_for_status()
        puuid = response.json()["puuid"]
        all_puuid.append(puuid)
    print(f"Found {len(all_puuid)} clients to get data for. ")     
    return all_puuid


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


print(get_player_rank(get_puuid(player)))
