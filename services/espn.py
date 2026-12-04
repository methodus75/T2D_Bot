"""ESPN Fantasy Football league client."""

from espn_api.football import League

from core.config import ESPN_S2, LEAGUE_ID, LEAGUE_YEAR, SWID


def create_league() -> League:
    return League(
        league_id=LEAGUE_ID,
        year=LEAGUE_YEAR,
        espn_s2=ESPN_S2,
        swid=SWID,
    )
