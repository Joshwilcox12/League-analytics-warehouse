"""Shared configuration and Snowflake connection helpers for Riot API ingestion."""

from contextlib import contextmanager
import os

from dotenv import load_dotenv
import snowflake.connector

PLATFORM_ROUTING = {
    "na1": {"account": "americas", "match": "americas"},
    "tw2": {"account": "asia", "match": "sea"},
}

TRACKED_PLAYERS = [
    ("stonedfly", "1998", "na1"),
    ("masterspacewater", "NA1", "na1"),
    ("blackythunder", "NA1", "na1"),
    ("mood swings", "9236", "na1"),
    ("ohwillybilly", "NA1", "na1"),
    ("21 Drew", "TTV", "na1"),
    ("kuronin", "NA1", "na1"),
    ("meeku", "zed", "na1"),
    ("PickleRichard", "CLOWN", "na1"),
    ("Vintram", "Vinny", "na1"),
    ("ziggyziggyzag", "1234", "tw2"),
]


def get_riot_headers() -> dict[str, str]:
    """Load the Riot API key from environment variables and return request headers."""
    load_dotenv(override=True)
    api_key = os.getenv("RIOT_API_KEY")
    if not api_key:
        raise ValueError("RIOT_API_KEY environment variable is not set.")
    return {"X-Riot-Token": api_key}


@contextmanager
def get_snowflake_connection():
    """Open a Snowflake connection with MFA support and guarantee cleanup on exit."""
    load_dotenv(override=True)
    conn_kwargs = {
        "user": os.getenv("SNOWFLAKE_USER"),
        "password": os.getenv("SNOWFLAKE_PASSWORD"),
        "account": os.getenv("SNOWFLAKE_ACCOUNT"),
        "warehouse": os.getenv("SNOWFLAKE_WAREHOUSE"),
        "database": os.getenv("SNOWFLAKE_DATABASE"),
        "schema": os.getenv("SNOWFLAKE_SCHEMA"),
        "authenticator": "username_password_mfa",
        "client_request_mfa_token": True,
    }

    try:
        cnx = snowflake.connector.connect(**conn_kwargs)
    except snowflake.connector.errors.DatabaseError as exc:
        if exc.errno == 394508:
            totp = input("Enter Snowflake MFA code: ")
            cnx = snowflake.connector.connect(**conn_kwargs, passcode=totp)
        else:
            raise

    print("Connected to Snowflake")
    try:
        yield cnx
    finally:
        cnx.close()
        print("Closed Snowflake connection")
