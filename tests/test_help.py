import os
import unittest
from types import SimpleNamespace

import discord

os.environ.setdefault("DISCORD_TOKEN", "test-token")
os.environ.setdefault("ESPN_S2", "test-session")
os.environ.setdefault("SWID", "test-swid")

from cogs.admin import AdminCog
from cogs.family import FamilyCog
from cogs.fantasy import FantasyCog
from cogs.general import GeneralCog
from core.bot import T2DBot
from core.config import GUILD_ID


class FakeInteractionResponse:
    def __init__(self, interaction):
        self.interaction = interaction

    def is_done(self):
        return False

    async def send_message(self, content, **kwargs):
        self.interaction.messages.append(content)
        self.interaction.send_options = kwargs


class FakeInteraction:
    def __init__(self):
        self.messages = []

        self.response = FakeInteractionResponse(self)


class HelpCommandTests(unittest.IsolatedAsyncioTestCase):
    async def test_help_lists_slash_groups_and_admin_prefix_groups(self):
        interaction = FakeInteraction()

        await GeneralCog.custom_help.callback(GeneralCog(), interaction)

        output = interaction.messages[-1]
        for command in (
            "/bday setme",
            "/bday removeme",
            "/bday list",
            "/fantasy standings",
            "/fantasy matchups",
            "/fantasy waivers",
            "/fantasy seasonawards",
            "!test",
            "!force",
        ):
            self.assertIn(command, output)
        self.assertNotIn("!fantasyhelp", output)
        self.assertNotIn("!espnhelp", output)
        allowed_mentions = interaction.send_options["allowed_mentions"]
        self.assertFalse(allowed_mentions.everyone)
        self.assertFalse(allowed_mentions.users)
        self.assertFalse(allowed_mentions.roles)


class CommandRegistrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_slash_groups_and_restricted_prefix_commands_register(self):
        bot = T2DBot(SimpleNamespace())
        try:
            await bot.add_cog(GeneralCog())
            await bot.add_cog(FamilyCog(bot))
            await bot.add_cog(FantasyCog(bot))
            await bot.add_cog(AdminCog(bot))

            slash_commands = {
                command.name: command
                for command in bot.tree.get_commands()
            }
            self.assertEqual(set(slash_commands), {"help", "bday", "fantasy"})
            self.assertEqual(
                {command.name for command in slash_commands["bday"].commands},
                {"setme", "removeme", "list"},
            )
            self.assertEqual(
                {
                    command.name
                    for command in slash_commands["fantasy"].commands
                },
                {"standings", "matchups", "waivers", "seasonawards"},
            )
            guild = discord.Object(id=GUILD_ID)
            bot.tree.copy_global_to(guild=guild)
            guild_commands = {
                command.name
                for command in bot.tree.get_commands(guild=guild)
            }
            self.assertEqual(guild_commands, {"help", "bday", "fantasy"})

            prefix_commands = {
                command.name for command in bot.commands
            }
            self.assertEqual(
                prefix_commands,
                {
                    "test",
                    "test_admin",
                    "test_bday",
                    "test_recap",
                    "force",
                    "force_recap",
                },
            )
            for name in prefix_commands:
                self.assertTrue(bot.get_command(name).checks, name)
        finally:
            await bot.close()


if __name__ == "__main__":
    unittest.main()
