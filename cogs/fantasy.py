"""Discord commands and scheduled recap for the fantasy league."""

import asyncio
import datetime
import logging
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands, tasks

from core.admin import (
    report_scheduled_task_failure,
    report_stale_league_year_warning,
)
from core.bot import T2DBot
from core.config import (
    ADMIN_ROLE_ID,
    LEAGUE_YEAR,
    NEW_YORK_TZ,
    RECAP_CHANNEL_ID,
    RECAP_ROLE_ID,
    RECAP_SEASON_ANCHOR,
)
from core.interactions import send_interaction_message
from services.fantasy import (
    generate_playoff_bracket_image,
    generate_recap_text,
    generate_season_awards,
)


logger = logging.getLogger(__name__)


def _forced_recap_prefix() -> str:
    return "🏈 📢 [LATE ENTRY]\n"


def _completed_week(now: datetime.datetime) -> int:
    return ((now.date() - RECAP_SEASON_ANCHOR).days // 7) + 1


class FantasyCog(commands.Cog):
    fantasy = app_commands.Group(
        name="fantasy",
        description="View league standings, matchups, waivers, and awards.",
    )

    def __init__(self, bot: T2DBot):
        self.bot = bot
        self.league = bot.league
        self._stale_year_warning_sent = False

    def cog_unload(self):
        self.tuesday_recap.cancel()

    async def _warn_if_stale_league_year(
        self,
        now: datetime.datetime,
    ) -> None:
        if (
            self._stale_year_warning_sent
            or now.month not in range(9, 13)
            or now.year <= LEAGUE_YEAR
        ):
            return

        self._stale_year_warning_sent = True
        await report_stale_league_year_warning(
            self.bot,
            now.year,
            LEAGUE_YEAR,
        )

    @fantasy.command(
        name="standings",
        description="View current league standings.",
    )
    async def get_standings(self, interaction: discord.Interaction):
        """Fetches the current league standings."""
        await interaction.response.defer(thinking=True)
        try:
            self.league.refresh()
            standings = self.league.standings()
            
            response = "**🏆 Current League Standings 🏆**\n"
            rank = 1
            for team in standings:
                if team is None:
                    continue
                    
                team_name = getattr(team, 'team_name', f"Team {team.team_id}")
                if str(team_name).strip().lower() in {"bye", "byes"}:
                    continue
                wins = getattr(team, 'wins', 0)
                losses = getattr(team, 'losses', 0)
                
                response += f"{rank}. **{team_name}** ({wins}-{losses})\n"
                rank += 1
                
            await send_interaction_message(interaction, response)
        except Exception:
            logger.exception("Error in standings")
            await send_interaction_message(
                interaction,
                "Failed to retrieve standings. Check bot logs.",
            )

    @fantasy.command(
        name="matchups",
        description="View this week's matchups and scores.",
    )
    async def get_matchups(self, interaction: discord.Interaction):
        """Fetches matchups and live scores for the current week."""
        await interaction.response.defer(thinking=True)
        try:
            self.league.refresh()
            current_week = self.league.current_week
            
            try:
                matchups = self.league.box_scores(current_week)
            except Exception:
                matchups = self.league.scoreboard(current_week)
                
            response = f"🏈 **Week {current_week} Matchups & Scores** 🏈\n"
            
            for match in matchups:
                if match is None:
                    continue
                    
                home_team = getattr(match, 'home_team', None)
                if home_team is not None:
                    home_name = getattr(home_team, 'team_name', "Unknown Team")
                    home_score = getattr(match, 'home_score', 0)
                else:
                    home_name = "BYE"
                    home_score = 0
                    
                away_team = getattr(match, 'away_team', None)
                if away_team is not None:
                    away_name = getattr(away_team, 'team_name', "Unknown Team")
                    away_score = getattr(match, 'away_score', 0)
                else:
                    away_name = "BYE"
                    away_score = 0
                
                response += f"⚡ **{home_name}** ({home_score}) vs. **{away_name}** ({away_score})\n"
                    
            await send_interaction_message(interaction, response)
        except Exception:
            logger.exception("Error in matchups")
            await send_interaction_message(
                interaction,
                "Failed to retrieve matchups. Check bot logs.",
            )

    @fantasy.command(
        name="waivers",
        description="List available free agents.",
    )
    async def get_waivers(self, interaction: discord.Interaction):
        """Lists top available free agents in the league."""
        await interaction.response.defer(thinking=True)
        try:
            free_agents = self.league.free_agents(size=10)
            
            if not free_agents:
                await send_interaction_message(
                    interaction,
                    "No free agents found or data is currently restricted.",
                )
                return

            response = "🔥 **Top Available Waiver Wire Targets** 🔥\n"
            response += "*Based on total points scored this season*\n\n"
            
            for player in free_agents:
                name = getattr(player, 'name', 'Unknown Player')
                position = getattr(player, 'position', 'N/A')
                pro_team = getattr(player, 'pro_team', 'FA')
                total_points = getattr(player, 'total_points', 0)
                
                response += f"🏃‍♂️ **{name}** ({position} - {pro_team.upper()}) | Total Pts: **{total_points:.1f}**\n"
                
            await send_interaction_message(interaction, response)
        except Exception:
            logger.exception("Error in waivers")
            await send_interaction_message(
                interaction,
                "Failed to retrieve waiver data.",
            )

    @fantasy.command(
        name="seasonawards",
        description="View season awards through the latest or a selected week.",
    )
    @app_commands.describe(through_week="An optional completed week (1-14)")
    async def season_awards_cmd(
        self,
        interaction: discord.Interaction,
        through_week: Optional[int] = None,
    ):
        """Displays seasonal superlatives through the latest or a selected week."""
        try:
            last_completed_week = min(self.league.current_week - 1, 14)
            if through_week is not None:
                if not 1 <= through_week <= 14:
                    await send_interaction_message(
                        interaction,
                        "Choose a week between 1 and 14.",
                    )
                    return
                if through_week > last_completed_week:
                    if last_completed_week < 1:
                        await send_interaction_message(
                            interaction,
                            "There are no completed weeks to calculate yet.",
                        )
                    else:
                        await send_interaction_message(
                            interaction,
                            f"Week {through_week} is not completed yet. "
                            f"ESPN data is available through Week "
                            f"{last_completed_week}."
                        )
                    return

            await interaction.response.defer(thinking=True)
            awards_output = generate_season_awards(
                self.league,
                max_week=through_week if through_week is not None else 14
            )
            await send_interaction_message(interaction, awards_output)
        except Exception:
            logger.exception("Error in seasonawards")
            await send_interaction_message(
                interaction,
                "Failed to calculate seasonal awards. Check bot logs.",
            )

    @tasks.loop(seconds=60)
    async def tuesday_recap(self):
        now = datetime.datetime.now(NEW_YORK_TZ)

        # Triggers every Tuesday at 8:00 AM America/New_York, including DST changes.
        if now.weekday() == 1 and now.hour == 8 and now.minute == 0:
            try:
                self.league.refresh()
                recap_week = _completed_week(now)

                # Stop automated recaps once the Week 14 Championship is finished.
                if recap_week > 14:
                    return

                channel_id = RECAP_CHANNEL_ID
                channel = self.bot.get_channel(channel_id)
                if channel is None:
                    channel = await self.bot.fetch_channel(channel_id)

                prefix = f"🏈 📢 Attention <@&{RECAP_ROLE_ID}>!\n"
                response = generate_recap_text(
                    self.league,
                    prefix,
                    target_week=recap_week,
                )
                bracket = (
                    generate_playoff_bracket_image(self.league, recap_week)
                    if recap_week >= 13
                    else None
                )
                if bracket is not None:
                    await channel.send(
                        response,
                        file=discord.File(
                            bracket,
                            filename=f"{LEAGUE_YEAR}_playoff_bracket_week_{recap_week}.png",
                        ),
                    )
                else:
                    await channel.send(response)
                await asyncio.sleep(60)
            except Exception as error:
                await report_scheduled_task_failure(
                    self.bot,
                    "Tuesday fantasy recap",
                    error,
                )

    @commands.command(name="test_recap")
    @commands.has_role(ADMIN_ROLE_ID)
    async def test_recap(self, ctx, week: int = None):
        """Admin test command to preview a week's recap."""
        try:
            self.league.refresh()
            await ctx.send("⚙️ Generating a live preview of the weekly recap...")
            response = generate_recap_text(
                self.league,
                "📊 [TEST PREVIEW]\n",
                target_week=week if week is not None else _completed_week(
                    datetime.datetime.now(NEW_YORK_TZ)
                ),
            )
            preview_week = (
                week
                if week is not None
                else _completed_week(datetime.datetime.now(NEW_YORK_TZ))
            )
            if preview_week >= 13:
                bracket = generate_playoff_bracket_image(
                    self.league,
                    preview_week,
                )
                if bracket is not None:
                    await ctx.send(
                        response,
                        file=discord.File(
                            bracket,
                            filename=(
                                f"{LEAGUE_YEAR}_playoff_bracket_"
                                f"week_{preview_week}.png"
                            ),
                        ),
                    )
                    return
            await ctx.send(response)
        except Exception:
            await ctx.send("Failed to run test recap. Check bot logs.")
            logger.exception("Error in testrecap")

    @commands.command(name="force_recap")
    @commands.has_role(ADMIN_ROLE_ID)
    async def force_recap(self, ctx):
        """Admin command to post the weekly recap."""
        try:
            self.league.refresh()
        except Exception:
            await ctx.send("Failed to refresh league data. Check bot logs.")
            logger.exception("Error refreshing league for forcerecap")
            return

        channel_id = RECAP_CHANNEL_ID
        channel = self.bot.get_channel(channel_id)

        if not channel:
            await ctx.send("❌ Error: Could not find the designated league channel.")
            return

        await ctx.send(
            f"⚙️ Forcing weekly recap... It will post to <#{channel_id}> shortly."
        )

        try:
            prefix = _forced_recap_prefix()
            recap_week = _completed_week(
                datetime.datetime.now(NEW_YORK_TZ)
            )
            response = generate_recap_text(
                self.league,
                prefix,
                target_week=recap_week,
            )
            bracket = (
                generate_playoff_bracket_image(self.league, recap_week)
                if recap_week >= 13
                else None
            )
            if bracket is not None:
                await channel.send(
                    response,
                    allowed_mentions=discord.AllowedMentions.none(),
                    file=discord.File(
                        bracket,
                        filename=f"{LEAGUE_YEAR}_playoff_bracket_week_{recap_week}.png",
                    ),
                )
            else:
                await channel.send(
                    response,
                    allowed_mentions=discord.AllowedMentions.none(),
                )
        except Exception:
            await ctx.send("Failed to execute force recap. Check bot logs.")
            logger.exception("Error in forcerecap")

    @commands.Cog.listener()
    async def on_ready(self):
        logger.info("Logged in as %s (ID: %s)", self.bot.user.name, self.bot.user.id)

        if not self.tuesday_recap.is_running():
            self.tuesday_recap.start()

        now = datetime.datetime.now(NEW_YORK_TZ)
        await self._warn_if_stale_league_year(now)


async def setup(bot: T2DBot) -> None:
    await bot.add_cog(FantasyCog(bot))
