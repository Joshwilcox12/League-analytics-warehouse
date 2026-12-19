WITH player_ranks AS (
    SELECT
        r.*,
        h.ordering,
        (h.ordering - 1) * 100 + r.league_points AS total_lp
    FROM {{ ref('stg_player_ranks') }} r
    LEFT JOIN {{ ref('rank_hierarchy') }} h
        ON r.tier = h.tier
        AND r.rank_division = h.rank_division
),

final AS (
    SELECT
        {{ dbt_utils.generate_surrogate_key([
            'loaded_at',
            'puuid'
        ]) }} AS unique_id,
        loaded_date,
        loaded_at,
        puuid,
        tier,
        rank_division,
        league_points,
        total_lp,
        total_lp - LAG(total_lp) OVER (
            PARTITION BY puuid
            ORDER BY loaded_at
        ) AS rank_change
    FROM player_ranks
)

SELECT * FROM final