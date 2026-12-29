with calculations as (

    select
        m.puuid,
        m.champion_key,
        m.queue_id,

        -- Combat
        sum(m.kills) as total_kills,
        sum(m.deaths) as total_deaths,
        sum(m.assists) as total_assists,

        {{ safe_divide('sum(m.kills + m.assists)', 'greatest(sum(m.deaths), 1)') }} as kda,

        -- Farming and duration
        sum(m.minion_kills) as total_minion_kills,
        sum(m.ally_jungle_kills + m.enemy_jungle_kills) as total_jungle_kills,
        sum(m.game_duration_seconds) as total_game_duration_seconds,

        {{ safe_divide('sum(m.minion_kills)', 'sum(m.game_duration_seconds / 60.0)') }} as lane_cs_per_min,
        {{ safe_divide('sum(m.ally_jungle_kills + m.enemy_jungle_kills)', 'sum(m.game_duration_seconds / 60.0)') }} as jungle_cs_per_min,

        -- Damage (exact champion damage from Riot payload; duration-weighted DPM)
        sum(m.total_damage_dealt_to_champions) as total_champion_damage,
        {{ safe_divide('sum(m.total_damage_dealt_to_champions)', 'sum(m.game_duration_seconds / 60.0)') }} as weighted_avg_dpm,

        round(
            avg(m.team_damage_percent) * 100,
            2
        ) as avg_team_damage_percent,

        -- Match outcomes
        coalesce(count_if(m.win = true), 0) as total_wins,
        coalesce(count_if(m.win = false), 0) as total_losses,
        count(*) as games_played,

        {{ safe_divide('coalesce(count_if(m.win = true), 0) * 100', 'count(*)') }} as win_rate

    from {{ ref('fct_player_matches') }} m

    group by
        m.puuid,
        m.champion_key,
        m.queue_id
)

select
    c.puuid,
    p.game_name,
    p.tag_line,

    c.champion_key,
    ch.champion_name,

    c.queue_id,
    q.queue_name,

    c.total_kills,
    c.total_deaths,
    c.total_assists,
    c.kda,

    c.total_minion_kills,
    c.total_jungle_kills,
    c.total_game_duration_seconds,
    c.lane_cs_per_min,
    c.jungle_cs_per_min,

    c.total_champion_damage,
    c.weighted_avg_dpm,
    c.avg_team_damage_percent,

    c.total_wins,
    c.total_losses,
    c.games_played,
    c.win_rate

from calculations c

left join {{ ref('dim_players') }} p
    on c.puuid = p.puuid

left join {{ ref('dim_champions') }} ch
    on c.champion_key = ch.champion_key

left join {{ ref('dim_queue_type') }} q
    on c.queue_id = q.queue_id
