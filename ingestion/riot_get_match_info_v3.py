import requests
import json
import os
from dotenv import load_dotenv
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

PLATFORM_ROUTING = {
    "na1": {"account": "americas", "match": "americas"},
    "tw2": {"account": "asia", "match": "sea"},
}

#client game name/tag/platform
player = [("stonedfly","1998","na1"),
           ("masterspacewater","NA1","na1"),
           ("blackythunder", "NA1","na1"),
               ("mood swings", "9236","na1"),
               ("ohwillybilly", "NA1","na1"),
               ("21 Drew", "TTV","na1"),
               ("kuronin", "NA1","na1"),
               ("meeku", "zed","na1"),
               ("PickleRichard","CLOWN","na1"),
               ("Vintram", "Vinny","na1"),
               ("ziggyziggyzag","1234","tw2")]








#first get unique id using player name/tag api

def get_puuid(player):
    
    all_puuid = []
    for game_name, tag_line, platform in player:
        account_region = PLATFORM_ROUTING[platform]["account"]
        url = f"https://{account_region}.api.riotgames.com/riot/account/v1/accounts/by-riot-id/{game_name}/{tag_line}"

        response = requests.get(url,headers=headers,timeout=30)
        response.raise_for_status()
        puuid = response.json()["puuid"]
        all_puuid.append((puuid, platform))
    print(f"Found {len(all_puuid)} clients to get data for. ")     
    return all_puuid



#now we need to look up the last 100 match id of each player

def get_match_id(all_puuid):
    print(f"Grabbing unique match id from all players")
    all_match_id = {}
    params ={"queue":"420",
             "start":"0",
             "count":"100"  }

    for puuid, platform in all_puuid:
        match_region = PLATFORM_ROUTING[platform]["match"]
        url = f"https://{match_region}.api.riotgames.com/lol/match/v5/matches/by-puuid/{puuid}/ids"

        response = requests.get(url,headers=headers,params=params,timeout=30)
        response.raise_for_status()

        for match_id in response.json():
            all_match_id[match_id] = match_region
    
    print(f"found {len(all_match_id)} unique match id")
    return all_match_id

#now we need to send this list of match id to snowflake table and query which ids we already have and don't so we get new match data to download

#first connect to snowflake

def query_snowflake_unique_match_id(all_match_id):


    if not all_match_id:
         print("No match IDs to check.")
         return []

    
    total_match_id = len(all_match_id)
    temp_sql_string = ",".join(["(%s)"] * total_match_id)
    query = f"""
            select all_match_id FROM (VALUES{temp_sql_string}) as client_id(all_match_id)
            where NOT EXISTS (
            select 1
            from LEAGUE_ANALYTICS.RAW.RIOT_MATCHES rm
            where rm.match_id = client_id.all_match_id)
    """
    with cnx.cursor() as cursor:
        cursor.execute(query, tuple(all_match_id))
        rows = cursor.fetchall()
    new_matches = [(match_id, all_match_id[match_id]) for (match_id,) in rows]
    print(f"New matches to download: {len(new_matches)}")

    return new_matches







def download_unique_matches(match_ids):
    match_data = []
    for match_id, match_region in match_ids:
        url = f'https://{match_region}.api.riotgames.com/lol/match/v5/matches/{match_id}'
        for attempt in range(3):
            response = requests.get(url, headers=headers, timeout=30)
            if response.status_code == 429:
                retry_after = int(response.headers.get("Retry-After", 5))
                print(f"Rate limited on {match_id}, sleeping {retry_after}s...")
                time.sleep(retry_after)
                continue
            response.raise_for_status()
            break
        else:
            response.raise_for_status()
        values = (response.json(),match_id)
        match_data.append(values)
        time.sleep(1.3)
    return match_data


def upload_matches_to_snowflake(match_data):
     if not match_data:
        print("No new matches to upload.")
        return
     
     total_list = []       
     for i, (match, match_id) in enumerate(match_data,start =1):
                    print(f"uploading {match_id}, {i} out of  {len(match_data)}")
                    payload = json.dumps(match)
                    values = (match_id, payload)
                    total_list.append(values)
     
     with cnx.cursor() as cursor:
         cursor.execute("""
                CREATE OR REPLACE TEMPORARY TABLE TEMP_RIOT_MATCHES (
                    match_id VARCHAR,
                    payload VARCHAR
                )
            """)

         cursor.executemany("""
                INSERT INTO TEMP_RIOT_MATCHES
                    (match_id, payload)
                VALUES (%s, %s)
            """, total_list)

         cursor.execute("""
                INSERT INTO LEAGUE_ANALYTICS.RAW.RIOT_MATCHES
                    (match_id, loaded_at, payload)
                SELECT
                    match_id,
                    CURRENT_TIMESTAMP(),
                    PARSE_JSON(payload)
                FROM TEMP_RIOT_MATCHES
            """)

     cnx.commit()
     print(f"Uploaded {len(total_list)} matches.")              



def run_match_ingestions(client_puuids):
    upload_matches_to_snowflake(download_unique_matches(query_snowflake_unique_match_id(get_match_id(client_puuids))))


    
if __name__ == "__main__":
   run_match_ingestions(get_puuid(player))

   