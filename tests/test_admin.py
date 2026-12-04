import datetime
import os
import unittest
from types import SimpleNamespace

from discord.ext import commands

os.environ.setdefault("DISCORD_TOKEN", "test-token")
os.environ.setdefault("ESPN_S2", "test-session")
os.environ.setdefault("SWID", "test-swid")

from cogs.admin import AdminCog
from cogs.family import FamilyCog
from cogs.fantasy import FantasyCog
from core import admin
from core.config import ADMIN_CHANNEL_ID, ADMIN_ROLE_ID, NEW_YORK_TZ


class FakeChannel:
    def __init__(self):
        self.messages = []

    async def send(self, content, **kwargs):
        self.messages.append((content, kwargs))


class FakeBot:
    def __init__(self, channel):
        self.channel = channel

    def get_channel(self, channel_id):
        if channel_id == ADMIN_CHANNEL_ID:
            return self.channel
        return None


class FakeContext:
    def __init__(self, channel_id):
        self.channel = SimpleNamespace(id=channel_id)
        self.messages = []

    async def send(self, content):
        self.messages.append(content)


class FakeMember:
    def __init__(self, roles):
        self.roles = roles

    def get_role(self, role_id):
        return next(
            (role for role in self.roles if role.id == role_id),
            None,
        )


class AdminChannelTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        admin._last_admin_alert_attempts.clear()
        self.channel = FakeChannel()
        self.bot = FakeBot(self.channel)

    async def test_scheduled_failure_alert_omits_error_details_and_mentions(self):
        error = RuntimeError("sensitive diagnostic detail")

        with self.assertLogs("core.admin", level="ERROR"):
            await admin.report_scheduled_task_failure(
                self.bot,
                "Birthday reminder",
                error,
            )

        content, options = self.channel.messages[0]
        self.assertIn("Birthday reminder", content)
        self.assertNotIn("sensitive diagnostic detail", content)
        allowed_mentions = options["allowed_mentions"]
        self.assertFalse(allowed_mentions.everyone)
        self.assertFalse(allowed_mentions.users)
        self.assertFalse(allowed_mentions.roles)

    async def test_repeated_failure_alerts_are_throttled_per_task(self):
        with self.assertLogs("core.admin", level="ERROR"):
            await admin.report_scheduled_task_failure(
                self.bot,
                "Tuesday fantasy recap",
                RuntimeError("first failure"),
            )
            await admin.report_scheduled_task_failure(
                self.bot,
                "Tuesday fantasy recap",
                RuntimeError("repeated failure"),
            )

        self.assertEqual(len(self.channel.messages), 1)

    async def test_stale_league_year_warning_does_not_ping(self):
        await admin.report_stale_league_year_warning(
            self.bot,
            runtime_year=2027,
            league_year=2026,
        )

        content, options = self.channel.messages[0]
        self.assertIn("configured league year is 2026", content)
        allowed_mentions = options["allowed_mentions"]
        self.assertFalse(allowed_mentions.everyone)
        self.assertFalse(allowed_mentions.users)
        self.assertFalse(allowed_mentions.roles)

    async def test_monthly_review_reminder_only_sends_on_first_day(self):
        cog = AdminCog(self.bot)

        await cog._send_monthly_review_reminder(
            datetime.datetime(2027, 1, 1, 9, 0, tzinfo=NEW_YORK_TZ)
        )
        await cog._send_monthly_review_reminder(
            datetime.datetime(2027, 1, 2, 9, 0, tzinfo=NEW_YORK_TZ)
        )

        self.assertEqual(len(self.channel.messages), 1)
        self.assertIn("Monthly admin check-in", self.channel.messages[0][0])

    async def test_admin_test_command_posts_only_in_configured_channel(self):
        cog = AdminCog(self.bot)
        ctx = FakeContext(ADMIN_CHANNEL_ID)

        await AdminCog.test_admin_channel.callback(cog, ctx)

        self.assertEqual(len(self.channel.messages), 1)
        content, options = self.channel.messages[0]
        self.assertIn("Admin-channel test successful", content)
        self.assertIn("No scheduled task was run", content)
        self.assertFalse(options["allowed_mentions"].everyone)
        self.assertEqual(ctx.messages, [])

    async def test_admin_test_command_refuses_other_channels(self):
        cog = AdminCog(self.bot)
        ctx = FakeContext(ADMIN_CHANNEL_ID + 1)

        await AdminCog.test_admin_channel.callback(cog, ctx)

        self.assertEqual(self.channel.messages, [])
        self.assertEqual(
            ctx.messages,
            ["Run this command inside the configured admin channel."],
        )

    def test_test_and_force_prefix_commands_require_the_configured_role(self):
        protected_commands = (
            AdminCog.list_test_commands,
            AdminCog.list_force_commands,
            AdminCog.test_admin_channel,
            FamilyCog.test_birthdays,
            FantasyCog.test_recap,
            FantasyCog.force_recap,
        )
        authorized_context = SimpleNamespace(
            guild=SimpleNamespace(),
            author=FakeMember([SimpleNamespace(id=ADMIN_ROLE_ID)]),
        )
        unauthorized_context = SimpleNamespace(
            guild=SimpleNamespace(),
            author=FakeMember([]),
        )

        for command in protected_commands:
            self.assertTrue(command.checks, command.name)
            self.assertTrue(command.checks[0](authorized_context), command.name)
            with self.assertRaises(commands.MissingRole):
                command.checks[0](unauthorized_context)


if __name__ == "__main__":
    unittest.main()
