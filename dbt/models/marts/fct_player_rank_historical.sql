with player_ranks as (
    select
        r.*,
        h.ordering,
        -- Iron IV (ordering=1) through Diamond I (ordering=28) span 0-99 LP per division (max 2,799).
        -- Master, Grandmaster, and Challenger share a single continuous LP ladder starting at 2,800.
        case
            when h.ordering >= 29 then 2800 + r.league_points
            else (h.ordering - 1) * 100 + r.league_points
        end as total_lp
    from {{ ref('stg_player_ranks') }} r
    left join {{ ref('rank_hierarchy') }} h
        on r.tier = h.tier
        and r.rank_division = h.rank_division
),

final as (
    select
        {{ dbt_utils.generate_surrogate_key([
            'loaded_at',
            'puuid'
        ]) }} as unique_id,
        loaded_date,
        loaded_at,
        puuid,
        tier,
        rank_division,
        ordering as rank_order,
        league_points,
        total_lp,
        total_lp - lag(total_lp) over (
            partition by puuid
            order by loaded_at
        ) as rank_change
    from player_ranks
)

select * from final
