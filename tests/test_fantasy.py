import datetime
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

os.environ.setdefault("DISCORD_TOKEN", "test-token")
os.environ.setdefault("ESPN_S2", "test-session")
os.environ.setdefault("SWID", "test-swid")

import cogs.fantasy as fantasy_cog_module
import services.espn as espn_service
import services.fantasy as fantasy_service
from cogs.fantasy import FantasyCog, _completed_week
from core.config import LEAGUE_ID, NEW_YORK_TZ


class FantasySeasonConfigurationTests(unittest.IsolatedAsyncioTestCase):
    def test_completed_week_uses_configured_season_anchor(self):
        anchor = datetime.date(2031, 9, 10)
        now = datetime.datetime(2031, 9, 16, tzinfo=NEW_YORK_TZ)

        with patch.object(fantasy_cog_module, "RECAP_SEASON_ANCHOR", anchor):
            self.assertEqual(_completed_week(now), 1)

    def test_recap_and_awards_use_non_2026_league_year(self):
        home_team = SimpleNamespace(team_name="Home")
        away_team = SimpleNamespace(team_name="Away")
        match = SimpleNamespace(
            home_team=home_team,
            away_team=away_team,
            home_score=120.0,
            away_score=100.0,
            home_lineup=[],
            away_lineup=[],
        )
        league = SimpleNamespace(
            current_week=15,
            box_scores=lambda week: [match],
            standings=lambda: [home_team, away_team],
        )

        with patch.object(fantasy_service, "LEAGUE_YEAR", 2031):
            recap = fantasy_service.generate_recap_text(
                league,
                target_week=14,
            )
            awards = fantasy_service.generate_season_awards(league)

        self.assertIn("2031 Fantasy Football season", recap)
        self.assertIn("2031 LEAGUE CHAMPION", recap)
        self.assertIn("2031 SEASONAL AWARDS", recap)
        self.assertNotIn("2026", recap)
        self.assertIn("2031 SEASONAL AWARDS", awards)
        self.assertNotIn("2026", awards)

    def test_espn_league_creation_uses_configured_league_year(self):
        with (
            patch.object(espn_service, "LEAGUE_YEAR", 2031),
            patch.object(espn_service, "League") as league_constructor,
        ):
            espn_service.create_league()

        self.assertEqual(
            league_constructor.call_args.kwargs["league_id"],
            LEAGUE_ID,
        )
        self.assertEqual(league_constructor.call_args.kwargs["year"], 2031)

    async def test_stale_year_warning_only_runs_once_in_season(self):
        bot = SimpleNamespace(league=SimpleNamespace())
        cog = FantasyCog(bot)
        early_year = datetime.datetime(2027, 8, 31, tzinfo=NEW_YORK_TZ)
        season_date = datetime.datetime(2027, 9, 1, tzinfo=NEW_YORK_TZ)

        with (
            patch.object(fantasy_cog_module, "LEAGUE_YEAR", 2026),
            patch.object(
                fantasy_cog_module,
                "report_stale_league_year_warning",
                new_callable=AsyncMock,
            ) as report_warning,
        ):
            await cog._warn_if_stale_league_year(early_year)
            await cog._warn_if_stale_league_year(season_date)
            await cog._warn_if_stale_league_year(season_date)

        report_warning.assert_awaited_once_with(bot, 2027, 2026)


if __name__ == "__main__":
    unittest.main()
