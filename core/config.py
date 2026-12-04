"""Configuration shared by the bot and its extensions."""

import os
from datetime import date
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv()

DISCORD_TOKEN = os.environ["DISCORD_TOKEN"]
ESPN_S2 = os.environ["ESPN_S2"]
SWID = os.environ["SWID"]

LEAGUE_ID = 1031098906
LEAGUE_YEAR = int(os.getenv("LEAGUE_YEAR", "2026"))
RECAP_SEASON_ANCHOR = date.fromisoformat(
    os.getenv("RECAP_SEASON_ANCHOR", "2026-09-15")
)

_DEFAULT_STATE_DIR = (
    Path("/home/ubuntu/t2d_bot_state")
    if os.path.isdir("/home/ubuntu")
    else Path(".state")
)
BOT_STATE_DIR = Path(os.getenv("BOT_STATE_DIR") or str(_DEFAULT_STATE_DIR))

NEW_YORK_TZ = ZoneInfo("America/New_York")

GUILD_ID = 1528916073146220604
ADMIN_ROLE_ID = 1578188652952166501
RECAP_CHANNEL_ID = 1552492353682415707
RECAP_ROLE_ID = 1552492639796858942
BIRTHDAY_LIST_CHANNEL_ID = 1532434358844264480
GENERAL_CHANNEL_ID = 1532544094759551076
ADMIN_CHANNEL_ID = 1578180344652243154
