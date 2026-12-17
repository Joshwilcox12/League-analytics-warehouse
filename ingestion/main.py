from riot_get_match_info_v3 import get_puuid,player, run_match_ingestions
from riot_get_player_rank import get_player_rank


if __name__ == "__main__":
    client_puuids = get_puuid(player)
    # run_match_ingestions(client_puuids)
    print(get_player_rank(client_puuids))