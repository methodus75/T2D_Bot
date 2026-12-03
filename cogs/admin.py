"""Admin-channel reminders and operational notices."""

import datetime
import logging

import discord
from discord.ext import commands, tasks

from core.admin import send_admin_message
from core.config import ADMIN_CHANNEL_ID, NEW_YORK_TZ


logger = logging.getLogger(__name__)


class AdminCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    def cog_unload(self):
        self.monthly_review_reminder.cancel()

    @commands.command(name="admintest")
    async def test_admin_channel(self, ctx: commands.Context) -> None:
        if ctx.channel.id != ADMIN_CHANNEL_ID:
            await ctx.send("Run this command inside the configured admin channel.")
            return

        try:
            await send_admin_message(
                self.bot,
                "🧪 Admin-channel test successful: the bot can post here. "
                "No scheduled task was run.",
            )
        except discord.HTTPException:
            logger.exception("Could not send the admin-channel test message")

    async def _send_monthly_review_reminder(
        self,
        now: datetime.datetime,
    ) -> None:
        if now.day != 1:
            return

        try:
            await send_admin_message(
                self.bot,
                "🗓️ Monthly admin check-in: review whether the bot's "
                "reminders and admin-channel alerts are still useful. "
                "No action is needed if everything is working as intended.",
            )
        except discord.HTTPException:
            logger.exception("Could not send the monthly admin review reminder")

    @tasks.loop(
        time=datetime.time(hour=9, minute=0, tzinfo=NEW_YORK_TZ)
    )
    async def monthly_review_reminder(self):
        now = datetime.datetime.now(NEW_YORK_TZ)
        await self._send_monthly_review_reminder(now)

    @monthly_review_reminder.before_loop
    async def before_monthly_review_reminder(self):
        await self.bot.wait_until_ready()

    @commands.Cog.listener()
    async def on_ready(self):
        if not self.monthly_review_reminder.is_running():
            self.monthly_review_reminder.start()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(AdminCog(bot))
