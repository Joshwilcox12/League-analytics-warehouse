select
r.loaded_at,
r.loaded_at::date as loaded_date,
r.payload:puuid::varchar as puuid,
lower(r.payload:tier::varchar) as tier,
r.payload:rank::varchar as rank_division,
r.payload:leaguePoints::int as league_points
from {{ source('raw', 'riot_player_ranks') }} r
