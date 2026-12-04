"""Discord client setup."""

import logging

import discord
from discord.ext import commands
from espn_api.football import League

from core.config import GUILD_ID


logger = logging.getLogger(__name__)


class T2DBot(commands.Bot):
    def __init__(self, league: League):
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True
        allowed_mentions = discord.AllowedMentions(
            users=True,
            roles=True,
            everyone=True,
        )
        super().__init__(
            command_prefix="!",
            intents=intents,
            allowed_mentions=allowed_mentions,
        )
        self.league = league
        self.remove_command("help")

    async def setup_hook(self):
        await self.load_extension("cogs.fantasy")
        await self.load_extension("cogs.family")
        await self.load_extension("cogs.general")
        await self.load_extension("cogs.admin")
        guild = discord.Object(id=GUILD_ID)
        self.tree.copy_global_to(guild=guild)
        synced_commands = await self.tree.sync(guild=guild)
        logger.info(
            "Synced %d application commands to the configured server.",
            len(synced_commands),
        )

    async def on_command_error(self, ctx, error):
        if isinstance(error, commands.MissingRole):
            await ctx.send(
                "You need the configured admin role to use this command.",
                allowed_mentions=discord.AllowedMentions.none(),
            )
            return

        await super().on_command_error(ctx, error)
