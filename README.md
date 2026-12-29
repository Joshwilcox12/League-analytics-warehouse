# Competitive Gaming Analytics | End-to-End Analytics Engineering Project

## Overview

This project demonstrates an end-to-end **ELT and Analytics Engineering** workflow built on match and player rank data from the Riot Games API.

Raw JSON payloads are extracted with Python and landed into Snowflake `VARIANT` tables, then transformed, tested, and documented with **dbt** into a Kimball-style star schema and reporting marts powering player performance and rank progression dashboards.

The warehouse answers questions such as:

- **Champion Performance:** Which champions do I perform best with across win rate, KDA, CS/min, and duration-weighted DPM?
- **Player Performance:** How does performance vary across recent games, roles, and rolling 20-game win rate trends?
- **Rank Progression:** How have ranked tier, division, and normalized League Points (LP) changed over time?
- **Team & Objective Performance (Planned):** How do team objectives such as dragons, barons, and early deaths correlate with winning?

## Technology Stack

| Technology | Purpose |
|---|---|
| Riot Games API | Multi-region match (`match-v5`), account (`account-v1`), and ranked (`league-v4`) data |
| Python | Modular extraction, rate-limit retry handling, and idempotent Snowflake loading |
| Snowflake | Cloud data warehouse (`RAW` JSON `VARIANT` landing + analytics schemas) |
| dbt | Staging flattening (`LATERAL FLATTEN`), incremental facts, macros, seeds, and automated testing |
| Tableau | Interactive performance and ranked progression dashboards |
| GitHub Actions | Automated CI for Python unit tests and `dbt parse` validation |

## Architecture

```mermaid
flowchart TD
    A["Riot Games API (Multi-Region)"] --> B["Python Ingestion (ingestion/main.py)"]

    B1["Shared PUUID Lookup + 429 Retry"] -.-> B

    B --> M["Match Ingestion (Idempotent MERGE)"]
    B --> R["Player Rank Snapshot Ingestion"]

    M --> C["Snowflake RAW.RIOT_MATCHES (VARIANT)"]
    R --> C2["Snowflake RAW.RIOT_RANKS (VARIANT)"]

    C --> D["dbt Staging: stg_match_participants"]
    C2 --> D2["dbt Staging: stg_player_ranks"]

    D --> E["dbt Analytics Marts"]
    D2 --> E

    S["dbt Seeds: queue_types & rank_hierarchy"] --> E
    MAC["dbt Macros: safe_divide"] -.-> E

    E --> H["fct_player_matches (Incremental)"]
    E --> I["dim_players / dim_champions / dim_date / dim_queue_type"]
    E --> J["player_champion_performance"]
    E --> K["fct_player_rank_historical"]

    H --> G["Tableau Dashboard"]
    I --> G
    J --> G
    K --> G

    classDef source fill:#dceafe,stroke:#6091c9,color:#172b4d
    classDef ingest fill:#fff0ce,stroke:#d6a344,color:#493713
    classDef warehouse fill:#d9f2ef,stroke:#4a9d95,color:#164b46
    classDef transform fill:#fce5dc,stroke:#d88970,color:#653728
    classDef viz fill:#e8def8,stroke:#9673c4,color:#42275e

    class A source
    class B,B1,M,R ingest
    class C,C2 warehouse
    class D,D2,E,H,I,J,K,S,MAC transform
    class G viz
```

## Project Structure

```text
├── .github/workflows/ci.yml      # GitHub Actions CI (Python unit tests + dbt parse)
├── ingestion/
│   ├── config.py                 # Region routing, tracked players, Snowflake context manager
│   ├── riot_api.py               # Shared Riot HTTP client with HTTP 429 retry + PUUID lookup
│   ├── match_ingestion.py        # Cross-player deduping, anti-join check, idempotent MERGE load
│   ├── rank_ingestion.py         # Periodic Ranked Solo/Duo snapshot extraction and load
│   └── main.py                   # Entry point coordinating match and rank ingestion
├── dbt/
│   ├── dbt_project.yml
│   ├── profiles.yml.example
│   ├── macros/safe_divide.sql    # Reusable division-by-zero helper macro
│   ├── seeds/                    # queue_types.csv, rank_hierarchy.csv
│   ├── models/
│   │   ├── staging/              # JSON flattening, typing, deduplication, source freshness
│   │   └── marts/                # Star schema dims, incremental facts, champion performance mart
│   └── tests/                    # Singular SQL data quality assertions
├── tests/test_ingestion.py       # Mocked unit tests for routing, retries, deduping, and MERGE
├── docs/                         # Business requirements and dashboard exports
├── requirements.txt
└── .env.example
```

## Pipeline Design & Engineering Decisions

### 1. Python Ingestion (`ingestion/`)

A central entry point (`ingestion/main.py`) resolves player PUUIDs once across multiple Riot regional clusters (`na1 -> americas`, `tw2 -> asia/sea`), opens a single managed Snowflake connection via a context manager, and runs two independent workflows:

- **Match Ingestion (`match_ingestion.py`):**
  1. Collects the last 100 Ranked Solo/Duo match IDs per tracked player and deduplicates them in memory (preventing duplicate downloads when tracked players appear in the same match).
  2. Stages candidate IDs into a temporary Snowflake table and anti-joins (`NOT EXISTS`) against `RAW.RIOT_MATCHES` so only unseen matches are requested from Riot.
  3. Downloads match JSON payloads through a shared HTTP client (`riot_api.py`) with automatic HTTP `429` (`Retry-After`) backoff.
  4. Loads payloads into `RAW.RIOT_MATCHES` using an idempotent **`MERGE`** statement so re-runs cannot create duplicate match records at the warehouse layer.
- **Player Rank Snapshot Ingestion (`rank_ingestion.py`):**
  - Because Riot's `league-v4` endpoint only returns a player's *current* rank, the pipeline appends timestamped snapshots to `RAW.RIOT_RANKS` to build a historical time-series dataset.
- **Why ELT over ETL:** Loading raw JSON directly into Snowflake `VARIANT` columns preserves the full API contract so new gameplay fields can be added in dbt without re-extracting historical matches.

### 2. dbt Staging Layer (`dbt/models/staging/`)

- **`stg_match_participants`:** Flattens the 10-element `payload:info:participants` array via Snowflake `LATERAL FLATTEN`, standardizes names and types, extracts exact `totalDamageDealtToChampions` (with DPM fallback), and deduplicates by `(match_id, puuid)` using `QUALIFY ROW_NUMBER() OVER (... ORDER BY loaded_at DESC) = 1`.
- **`stg_player_ranks`:** Extracts `puuid`, lowercased `tier`, `rank_division`, `league_points`, and `loaded_at` for downstream time-series modeling.
- **Source Freshness:** Both raw sources define `loaded_at_field` and `freshness` thresholds (`warn_after` / `error_after`) in YAML.

### 3. dbt Seeds & Macros

- **`queue_types.csv` & `rank_hierarchy.csv`:** Static reference tables managed as dbt seeds so queue labels and numeric rank ordering stay version-controlled without sprawling `CASE` statements.
- **`safe_divide` (`dbt/macros/safe_divide.sql`):** Reusable Jinja macro encapsulating float casting, `NULLIF(..., 0)` protection, and rounding across mart metric calculations.

### 4. dbt Analytics Marts (`dbt/models/marts/`)

| Model | Materialization | Grain | Purpose |
|---|---|---|---|
| `dim_players` | Table | 1 row per `puuid` | Latest Riot ID (`game_name`, `tag_line`) per player |
| `dim_champions` | Table | 1 row per `champion_key` | Surrogate-keyed champion dimension |
| `dim_date` | Table | 1 row per calendar date | Generated date spine (`2020-01-01` + 5,000 days) |
| `dim_queue_type` | Table | 1 row per `queue_id` | Human-readable queue names from seed |
| `fct_player_matches` | **Incremental (`merge`)** | 1 row per player per match | Non-remake Ranked Solo/Duo (`queue_id = 420`) performance facts, watermarked by `loaded_at` |
| `fct_player_rank_historical` | Table | 1 row per player per snapshot | Normalized `total_lp` progression and snapshot-to-snapshot `rank_change` via `LAG()` |
| `player_champion_performance` | Table | 1 row per player, champion, queue | Aggregated combat, farming, damage, and win-rate metrics for BI |

#### Key Modeling Decisions

- **Additive vs. Non-Additive Metrics:** In `player_champion_performance`, base additive measures (`total_wins`, `games_played`, `total_kills`, `total_deaths`, `total_assists`, `total_champion_damage`, `total_game_duration_seconds`) are exposed alongside pre-computed ratios. This allows Tableau to dynamically recalculate win rate, KDA, CS/min, and duration-weighted DPM across any filter combination without averaging averages.
- **Apex-Tier LP Normalization:** In `fct_player_rank_historical`, Iron IV through Diamond I map cleanly to `0–2,799` via `(ordering - 1) * 100 + league_points`. Because Master, Grandmaster, and Challenger share a single continuous LP ladder above Diamond I (rather than capping at 99 LP per tier), Apex tiers (`ordering >= 29`) normalize to `2800 + league_points`.

## Data Quality, Testing & CI

Quality is verified across both the Python ingestion layer and the dbt transformation layer:

- **Generic dbt tests:** `unique`, `not_null`, `accepted_values` (`tier`, `rank_division`, `win`), `relationships` (referential integrity from `fct_player_matches` to all 4 dimension tables), and `dbt_utils.unique_combination_of_columns` enforcing the 3-column grain of `player_champion_performance`.
- **Singular SQL tests (`dbt/tests/`):**
  - `assert_win_loss_equals_games_played.sql`: verifies `total_wins + total_losses = games_played`.
  - `assert_valid_match_participant_count.sql`: verifies every Ranked Solo/Duo match contains exactly 10 participants.
- **Python unit tests (`tests/test_ingestion.py`):** Mocked tests covering multi-region routing, HTTP 429 retry backoff, cross-player match deduplication, empty-input guards, `MERGE` execution, and rank queue filtering.
- **GitHub Actions CI (`.github/workflows/ci.yml`):** Automatically runs the Python unit test suite and `dbt parse --warn-error` on every push and pull request.

## How to Run Locally

### 1. Prerequisites & Installation

```bash
python -m venv .venv
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
# macOS / Linux
# source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Configure Environment & Snowflake Tables

Copy `.env.example` to `.env` and fill in your Riot API key and Snowflake credentials:

```bash
cp .env.example .env
```

Create the raw landing tables in Snowflake:

```sql
CREATE DATABASE IF NOT EXISTS LEAGUE_ANALYTICS;
CREATE SCHEMA IF NOT EXISTS LEAGUE_ANALYTICS.RAW;

CREATE TABLE IF NOT EXISTS LEAGUE_ANALYTICS.RAW.RIOT_MATCHES (
    match_id VARCHAR,
    loaded_at TIMESTAMP_NTZ,
    payload VARIANT
);

CREATE TABLE IF NOT EXISTS LEAGUE_ANALYTICS.RAW.RIOT_RANKS (
    puuid VARCHAR,
    loaded_at TIMESTAMP_NTZ,
    payload VARIANT
);
```

Copy `dbt/profiles.yml.example` to `~/.dbt/profiles.yml` (or set the Snowflake environment variables it references).

### 3. Run the Pipeline & Tests

```bash
# Run Python unit tests (no credentials required)
python -m unittest discover -s tests -v

# Extract & load raw Riot data into Snowflake
python -m ingestion.main

# Transform, seed, and test with dbt
dbt deps --project-dir dbt
dbt seed --project-dir dbt
dbt build --project-dir dbt
```

## Dashboard Preview

Tableau connects directly to the Snowflake analytics marts to surface champion breakdowns, rolling 20-game win rate trends, role splits, recent match history, and historical rank progression.

![Player Performance Dashboard](docs/visual1.png)

### Detailed Player Statistics

![Detailed Statistics](docs/visual-page2.png)

[View Full Dashboard Report (PDF)](docs/visual.pdf)

## Roadmap

- **Orchestration:** Schedule automated ingestion and `dbt build` runs via Airflow, Dagster, or GitHub Actions.
- **Team & Objective Modeling:** Add team-level fact models for dragon souls, barons, towers, and early-game deaths (see [docs/business_requirements.md](docs/business_requirements.md)).
- **Player History Snapshots:** Add a dbt Snapshot (SCD Type 2) on `dim_players` to track Riot ID name changes over time.
