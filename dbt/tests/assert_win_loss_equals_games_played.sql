-- Fails if any aggregated champion performance record has wins + losses != games_played.
select
    puuid,
    champion_key,
    queue_id,
    total_wins,
    total_losses,
    games_played
from {{ ref('player_champion_performance') }}
where total_wins + total_losses != games_played
