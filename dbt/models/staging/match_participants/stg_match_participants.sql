select
    -- match metadata
    r.match_id,
    r.loaded_at,
    r.payload:info:gameDuration::number as game_duration_seconds,
    p.value:puuid::varchar as puuid,
    r.match_id || '-' || p.value:puuid::varchar as match_participant_key,
    r.payload:info:queueId::int as queue_id,
    to_timestamp(r.payload:info:gameStartTimestamp::number / 1000) as game_start_timestamp,
    to_timestamp(r.payload:info:gameEndTimestamp::number / 1000) as game_end_timestamp,

    -- player attributes
    p.value:riotIdGameName::varchar as game_name,
    p.value:riotIdTagline::varchar as tag_line,
    p.value:championName::varchar as champion_name,
    p.value:lane::varchar as lane,

    -- combat metrics
    p.value:kills::int as kills,
    p.value:deaths::int as deaths,
    p.value:assists::int as assists,
    coalesce(
        p.value:totalDamageDealtToChampions::int,
        round(
            p.value:challenges:damagePerMinute::float
            * (r.payload:info:gameDuration::number / 60.0)
        )::int
    ) as total_damage_dealt_to_champions,
    round(p.value:challenges:damagePerMinute::float, 2) as dpm,
    p.value:challenges:teamDamagePercentage::number(10, 8) as team_damage_percent,

    -- farming & economy
    p.value:totalMinionsKilled::int as minion_kills,
    p.value:totalEnemyJungleMinionsKilled::int as enemy_jungle_kills,
    p.value:totalAllyJungleMinionsKilled::int as ally_jungle_kills,
    p.value:goldEarned::int as gold_earned,

    -- match outcome
    p.value:win::boolean as win,
    p.value:gameEndedInEarlySurrender::boolean as is_remake
from {{ source('raw', 'riot_matches') }} r,
lateral flatten(
    input => r.payload:info:participants
) p

qualify row_number() over (
    partition by r.match_id, p.value:puuid::varchar
    order by r.loaded_at desc
) = 1
