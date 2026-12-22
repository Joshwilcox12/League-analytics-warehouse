# Competitive Gaming Analytics | End-to-End Analytics Engineering Project

## Overview

This project demonstrates an end-to-end analytics engineering workflow using match and player rank data collected from the Riot Games API.

The goal is to transform raw League of Legends data into reliable, analytics-ready datasets that allow players to understand their performance, track ranked progression, identify strengths and weaknesses, and make data-driven decisions to improve their gameplay.

The project is designed to answer questions such as:

- **Champion Performance:** Which champions do I perform best with, based on win rate, KDA, and other performance metrics?
- **Player Performance:** How does my performance vary across different matches and champions?
- **Rank Progression:** How has my rank and League Points (LP) changed over time?
- **Gameplay Analysis:** How do metrics such as damage dealt, vision score, and early-game deaths relate to match outcomes?
- **Team Performance (Planned):** How do team objectives, such as dragons, barons, and first towers, relate to winning games?

## Technology Stack

| Technology | Purpose |
|---|---|
| Riot Games API | Match and player rank data |
| Python | Data extraction and ingestion |
| Snowflake | Cloud data warehouse |
| dbt | Data transformation, modeling, and testing |
| Tableau | Data visualization and reporting |
| Git & GitHub | Version control and development workflow |

## Project Objectives

The primary focus of this project is to apply analytics engineering principles to a real-world data pipeline, including:

- **Data Ingestion:** Extract match and player rank data from the Riot Games API using Python and load it into Snowflake.
- **Data Modeling:** Transform nested JSON data into structured fact and dimension tables using dbt.
- **Historical Tracking:** Capture player rank snapshots to analyze ranked progression over time.
- **Data Quality:** Implement automated tests to validate data integrity and uniqueness.
- **Metric Definitions:** Establish consistent definitions for metrics such as win rate, KDA, damage per minute, and ranked progression.
- **Data Visualization:** Build dashboards that allow users to explore player performance and rank history.
- **Pipeline Reliability:** Handle duplicate records, API limitations, and unexpected data issues throughout the pipeline.

## League Analytics Warehouse — Architecture

```mermaid
flowchart TD
    A["Riot Games API"] --> B["Python Ingestion"]

    B1["Shared PUUID Lookup"] -.-> B

    B --> M["Match Ingestion"]
    B --> R["Player Rank Ingestion"]

    M --> C["Snowflake RAW - Match Data"]
    R --> C2["Snowflake RAW - Rank Snapshots"]

    C --> D["dbt Staging - Matches"]
    C2 --> D2["dbt Staging - Player Ranks"]

    D --> E["dbt Analytics Marts"]
    D2 --> E

    S["dbt Seeds - Queue Types and Rank Hierarchy"] --> E

    E --> H["Player Match Facts"]
    E --> I["Player and Champion Dimensions"]
    E --> J["Champion Performance"]
    E --> K["Player Rank History"]

    H --> G["Tableau"]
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
    class D,D2,E,H,I,J,K,S transform
    class G viz
```

### Riot Games API — Python Ingestion

The ingestion pipeline collects two types of data from the Riot Games API:

- Historical match data.
- Player rank snapshots.

A central Python entry point coordinates both ingestion workflows and retrieves player PUUIDs once before passing them to the individual ingestion functions.

#### Match Ingestion

The match ingestion process follows four steps:

1. Retrieve player PUUIDs using their Riot IDs.
2. Collect the last 100 match IDs associated with each player.
3. Compare collected match IDs against existing Snowflake records to identify new matches.
4. Download new match payloads and load them into Snowflake.

#### Player Rank Ingestion

The player rank ingestion process follows three steps:

1. Reuse the player PUUIDs retrieved by the main ingestion script.
2. Retrieve ranked information for each tracked player from the Riot Games API.
3. Load rank payloads into Snowflake with an ingestion timestamp.

Unlike match data, which represents completed events, player rank data represents a player's ranked status at the time of extraction.

By retaining historical snapshots instead of overwriting previous rank records, the pipeline can track changes in rank and League Points over time.

#### Design Decisions

I separated match ingestion and rank ingestion into independent Python modules while using a central entry point to coordinate both workflows.

This allows me to reuse player identifiers, reduce unnecessary API calls, and maintain each ingestion process independently.

Because multiple tracked players can participate in the same match, I deduplicate match IDs before downloading match details. This reduces API calls, minimizes unnecessary data downloads, and prevents redundant match ingestion.

I chose to load raw JSON data directly into Snowflake to preserve the original API responses and practice an ELT workflow. Instead of transforming the data in Python, I use dbt to handle transformations inside Snowflake.

### Snowflake RAW Layer

The raw layer stores data collected from the Riot Games API within the `RAW` schema of the `LEAGUE_ANALYTICS` Snowflake database.

#### Raw Match Data

The `RIOT_MATCHES` table contains three columns:

- `match_id`: Unique identifier for each match.
- `loaded_at`: Timestamp of when the match was loaded into Snowflake.
- `payload`: Original JSON data returned from the Riot Games API.

#### Raw Player Rank Data

The raw rank table stores player rank API responses and ingestion timestamps.

The rank payload contains information such as:

- Player PUUID.
- Ranked tier.
- Ranked division.
- League Points (LP).

Historical rank snapshots are retained to support time-series analysis and ranked progression tracking.

### dbt Staging Models

The staging layer transforms raw JSON payloads into structured, consistently named, and correctly typed datasets.

#### Match Staging

The match staging model uses Snowflake's `LATERAL FLATTEN` function to separate the 10 participants in each match into individual rows.

I also cleaned up field names, converted data types, and removed duplicate match-participant records to ensure each player only has one record per match.

#### Player Rank Staging

The `stg_player_ranks` model extracts ranked information from raw JSON payloads.

The staging model standardizes fields such as:

- `loaded_at`
- `puuid`
- `tier`
- `rank_division`
- `league_points`

The ingestion timestamp is preserved to support historical analysis and distinguish rank observations collected at different times.

### dbt Seeds

I use dbt seeds to manage small, relatively static reference datasets.

#### Queue Types

The queue type seed maps Riot Games queue identifiers to human-readable queue names.

This makes analytical models easier to understand without hardcoding queue descriptions throughout SQL transformations.

#### Rank Hierarchy

I created a rank hierarchy seed to map ranked tiers and divisions to numerical ordering values.

| Tier | Division | Rank Order |
|---|---|---:|
| Iron | IV | 1 |
| Iron | III | 2 |
| Bronze | IV | 5 |
| Silver | IV | 9 |
| Gold | IV | 13 |
| Platinum | IV | 17 |
| Emerald | IV | 21 |
| Diamond | IV | 25 |
| Diamond | I | 28 |
| Master | I | 29 |
| Grandmaster | I | 30 |
| Challenger | I | 31 |

The table above shows selected values from the rank hierarchy.

**Design Decision**

Rank tiers and divisions are categorical values that cannot be sorted correctly using alphabetical ordering.

By assigning each rank a numerical value, I can consistently sort ranks, identify promotions and demotions, and analyze ranked progression without embedding complex `CASE` statements in multiple models.

### dbt Analytics Marts

After cleaning the data in staging, I use dbt to create fact tables, dimension tables, and aggregated performance models.

The fact tables contain measurable events and observations, while dimension tables contain descriptive information about players, champions, and queue types.

I separated these tables to make the data easier to query, avoid repeating descriptive information, and allow different analyses to reuse the same datasets.

#### Player Match Fact

The `fct_player_matches` model contains individual match performance data, including:

- Kills, deaths, and assists.
- Match outcomes.
- Game duration.
- Farming statistics.
- Damage metrics.

**Grain:** One row per player per match.

I chose this grain because each player has their own performance statistics within a match. This allows me to analyze individual player performance and aggregate results across matches, champions, and queue types.

#### Champion Performance

The champion performance model aggregates player match statistics to calculate performance metrics for each player, champion, and queue type.

**Grain:** One row per player, champion, and queue type.

The model includes:

- Games played, total wins, and total losses.
- Win rate.
- Total kills, deaths, and assists.
- Aggregate KDA.
- Lane and jungle CS per minute.
- Duration-weighted damage per minute.
- Average team damage contribution.

**Metric Design Decisions**

I separated additive measures from non-additive metrics to support accurate aggregation in downstream visualization tools.

For example, averaging win rates across champions can produce incorrect results when each champion has a different number of games played.

Instead, the model exposes total wins and games played so that win rate can be recalculated at different reporting grains.

The same approach is applied to KDA, CS per minute, and damage per minute.

For duration-based metrics, I use total game duration as the denominator rather than giving every match equal weight regardless of its length.

#### Player Rank History

The player rank history model transforms individual rank snapshots into an analytics-ready dataset for tracking ranked progression.

The model includes:

- Player PUUID.
- Rank observation timestamp and date.
- Ranked tier and division.
- League Points.
- Numerical rank ordering.
- Normalized rank progression score.
- Changes in rank progression between observations.

**Grain:** One row per player per rank observation timestamp, assuming one ranked queue is tracked.

**Design Decisions**

I chose a periodic snapshot approach because the Riot Games rank endpoint provides a player's ranked status at the time of extraction rather than a complete history of rank changes.

By collecting and retaining snapshots over time, I can build my own historical dataset.

I use the rank hierarchy seed to convert categorical rank values into numerical ordering values. This allows ranked progression to be represented consistently across different tiers and divisions.

A normalized rank progression score combines rank ordering and League Points to support visualization and comparison between observations.

Window functions allow me to compare observations with previous records and identify changes in ranked progression.

Because rank information is collected periodically, changes represent differences between captured observations rather than exact LP changes from individual matches.

## Data Quality & Testing

I use dbt tests to check data quality in both staging and marts models.

The main tests I implemented were:

- **Unique:** Checks that important identifiers, such as match-participant keys and player PUUIDs, do not contain duplicates.
- **Not Null:** Checks that important fields, such as match IDs, PUUIDs, and champion keys, are not missing values.

These tests help catch data issues before the models are used for analysis.

For example, duplicate match-participant records could cause incorrect game counts, win rates, and other performance metrics.

Historical rank data also requires careful grain management because multiple observations for the same player are expected. Uniqueness must be evaluated using the observation key rather than the player PUUID alone.

Additional tests for business rules and metric calculations are planned.

## Data Visualization

Tableau is connected directly to Snowflake to explore the analytics-ready dbt models.

The dashboards are currently under development and are intended to support:

- Overall player performance.
- Champion performance comparisons.
- Win rate and KDA analysis.
- Farming and damage efficiency.
- Historical rank progression.
- League Points changes over time.

Additive measures exposed by the dbt models allow Tableau to dynamically recalculate metrics when users filter or aggregate data across different champions and queue types.

## Future Improvements

- **Data Visualization:** Expand Tableau dashboards to include interactive player performance and ranked progression analysis.
- **Team Performance:** Expand team-level analysis to explore objectives such as dragons, barons, and towers.
- **Additional Data Tests:** Validate business rules, model grain, participant counts, and calculated metrics.
- **Rank Tracking:** Improve snapshot frequency, duplicate observation handling, and support for multiple ranked queue types.
- **Pipeline Reliability:** Improve error handling, retry logic, logging, and ingestion monitoring.
- **Orchestration:** Automate the ingestion and dbt transformation workflows.
- **CI/CD:** Implement automated validation of dbt models and tests when changes are submitted through GitHub pull requests.




## Dashboard Preview

![Player Performance Dashboard](docs/visual1.png)

### Detailed Player Statistics

![Detailed Statistics](docs/visual-page2.png)

[View Full Dashboard Report (PDF)](docs/visual.pdf)