-- Fails if any standard 5v5 Ranked Solo/Duo match does not contain exactly 10 participants.
select
    match_id,
    count(*) as participant_count
from {{ ref('stg_match_participants') }}
where queue_id = 420
group by match_id
having count(*) != 10
