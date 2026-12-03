import datetime
import os
import unittest
from types import SimpleNamespace

os.environ.setdefault("DISCORD_TOKEN", "test-token")
os.environ.setdefault("ESPN_S2", "test-session")
os.environ.setdefault("SWID", "test-swid")

from cogs.admin import AdminCog
from core import admin
from core.config import ADMIN_CHANNEL_ID, NEW_YORK_TZ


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


if __name__ == "__main__":
    unittest.main()
