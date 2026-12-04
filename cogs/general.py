"""General-purpose commands for the family Discord server."""

import discord
from discord import app_commands
from discord.ext import commands

from core.interactions import send_interaction_message


class GeneralCog(commands.Cog):
    @app_commands.command(name="help", description="Show the bot's commands.")
    async def custom_help(self, interaction: discord.Interaction):
        """Lists slash commands and restricted admin prefix commands."""
        response = (
            "👋 **Bot Commands** 👋\n\n"
            "🎂 **Birthdays (`/bday`)**\n"
            "`/bday setme` - Opt in to or update a birthday reminder.\n"
            "`/bday removeme` - Remove your birthday entry.\n"
            "`/bday list` - View upcoming birthdays.\n\n"
            "🏈 **Fantasy (`/fantasy`)**\n"
            "`/fantasy standings` - View league standings.\n"
            "`/fantasy matchups` - View this week's matchups and scores.\n"
            "`/fantasy waivers` - View available free agents.\n"
            "`/fantasy seasonawards` - View season awards.\n\n"
            "🔒 **Admin prefix commands** (configured admin role required)\n"
            "`!test` and `!force` list available admin commands."
        )
        await send_interaction_message(interaction, response)


async def setup(bot):
    await bot.add_cog(GeneralCog())
