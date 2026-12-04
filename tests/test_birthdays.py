import datetime
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

os.environ.setdefault("DISCORD_TOKEN", "test-token")
os.environ.setdefault("ESPN_S2", "test-session")
os.environ.setdefault("SWID", "test-swid")

import discord

import cogs.family as family_module
from cogs.family import FamilyCog, _birthday_occurrence
from services.birthdays import BirthdayEntry, parse_birthday_entries


class BirthdayParserTests(unittest.TestCase):
    def test_parses_month_day_and_ignores_years_and_invalid_lines(self):
        messages = [
            SimpleNamespace(
                content=(
                    "<@123> - 04/23\n"
                    "Bob Smith - 2-29-1988\n"
                    "Invalid - 02/30/1990\n"
                    "ISO date - 1990-03-04\n"
                    "No date"
                ),
                mentions=[SimpleNamespace(id=123, display_name="Alice")],
            )
        ]

        entries = parse_birthday_entries(messages)

        self.assertEqual(
            [(entry.month, entry.day, entry.name) for entry in entries],
            [(4, 23, "Alice"), (2, 29, "Bob Smith")],
        )


class BirthdayDateTests(unittest.TestCase):
    def test_february_29_occurrence_and_observed_day(self):
        leap_birthday = BirthdayEntry(2, 29, "Leap Birthday", user_id=123)

        self.assertEqual(
            _birthday_occurrence(leap_birthday, 2025),
            datetime.date(2025, 2, 28),
        )
        self.assertEqual(
            _birthday_occurrence(leap_birthday, 2028),
            datetime.date(2028, 2, 29),
        )
        self.assertTrue(
            FamilyCog._matches_birthday_date(
                leap_birthday,
                datetime.date(2025, 2, 28),
            )
        )
        self.assertFalse(
            FamilyCog._matches_birthday_date(
                leap_birthday,
                datetime.date(2028, 2, 28),
            )
        )


class FakeMessage:
    def __init__(self, message_id, content, author_id=99, mentions=()):
        self.id = message_id
        self.content = content
        self.author = SimpleNamespace(id=author_id)
        self.mentions = list(mentions)
        self.deleted = False

    async def delete(self):
        self.deleted = True

    async def edit(self, content):
        self.content = content


class FakeChannel:
    def __init__(self, channel_id, messages=()):
        self.id = channel_id
        self.messages = list(messages)
        self.sent = []
        self.members = {}
        self.fetch_members = {}
        self.fetch_member_calls = []
        self.guild = SimpleNamespace(
            get_member=self.members.get,
            fetch_member=self._fetch_member,
        )
        self.history_limit = None

    async def _fetch_member(self, user_id):
        self.fetch_member_calls.append(user_id)
        return self.fetch_members[user_id]

    async def history(self, limit=None):
        self.history_limit = limit
        for message in list(self.messages):
            yield message

    async def send(self, content, **kwargs):
        self.sent.append((content, kwargs))
        message = FakeMessage(100 + len(self.sent), content)
        self.messages.append(message)
        return message


class FailOnceChannel(FakeChannel):
    def __init__(self, channel_id, fail_on_call):
        super().__init__(channel_id)
        self.fail_on_call = fail_on_call
        self.failed = False

    async def send(self, content, **kwargs):
        if (
            not self.failed
            and len(self.sent) + 1 == self.fail_on_call
        ):
            self.failed = True
            raise RuntimeError("simulated send failure")
        return await super().send(content, **kwargs)


class FakeBot:
    def __init__(self, channels):
        self.channels = channels
        self.user = SimpleNamespace(id=99)

    def get_channel(self, channel_id):
        return self.channels.get(channel_id)

    async def fetch_channel(self, channel_id):
        return self.channels[channel_id]

    def get_user(self, user_id):
        return SimpleNamespace(
            name=f"User{user_id}",
            display_name=f"User{user_id}",
        )


class FakeContext:
    def __init__(self, user_id=42, name="Alice"):
        self.author = SimpleNamespace(
            id=user_id,
            name=name,
            display_name=name,
        )
        self.messages = []

    async def send(self, content, **kwargs):
        self.messages.append((content, kwargs))


class FakeInteractionResponse:
    def __init__(self, interaction):
        self.interaction = interaction
        self.done = False

    def is_done(self):
        return self.done

    async def defer(self, **kwargs):
        self.done = True
        self.defer_options = kwargs

    async def send_message(self, content, **kwargs):
        self.done = True
        self.interaction.messages.append((content, kwargs))


class FakeInteractionFollowup:
    def __init__(self, interaction):
        self.interaction = interaction

    async def send(self, content, **kwargs):
        self.interaction.messages.append((content, kwargs))


class FakeInteraction:
    def __init__(self, user_id=42, name="Alice"):
        self.user = SimpleNamespace(
            id=user_id,
            name=name,
            display_name=name,
        )
        self.guild = None
        self.messages = []
        self.response = FakeInteractionResponse(self)
        self.followup = FakeInteractionFollowup(self)


class FrozenDateTime(datetime.datetime):
    current = (2025, 2, 28, 8, 30)

    @classmethod
    def now(cls, tz=None):
        return cls(*cls.current, tzinfo=tz)


class BirthdayCogTests(unittest.IsolatedAsyncioTestCase):
    async def test_reminder_state_prevents_duplicate_after_restart(self):
        FrozenDateTime.current = (2025, 2, 28, 8, 30)
        birthday_channel_id = family_module.BIRTHDAY_LIST_CHANNEL_ID
        general_channel_id = family_module.GENERAL_CHANNEL_ID
        birthday_channel = FakeChannel(
            birthday_channel_id,
            [
                FakeMessage(1, "Alice - 02/28"),
                FakeMessage(2, "Bob - 03/14"),
            ],
        )
        general_channel = FakeChannel(general_channel_id)
        bot = FakeBot(
            {
                birthday_channel_id: birthday_channel,
                general_channel_id: general_channel,
            }
        )

        with tempfile.TemporaryDirectory() as state_dir:
            with (
                patch.object(family_module, "BOT_STATE_DIR", Path(state_dir)),
                patch.object(family_module.datetime, "datetime", FrozenDateTime),
            ):
                await FamilyCog.birthday_reminder.coro(FamilyCog(bot))
                await FamilyCog.birthday_reminder.coro(FamilyCog(bot))

            with (Path(state_dir) / "bday_state.json").open(
                encoding="utf-8"
            ) as state_file:
                state = json.load(state_file)

        self.assertEqual(state, {"last_sent_date": "2025-02-28"})
        self.assertEqual(len(general_channel.sent), 2)

    async def test_partial_send_retries_and_persists_only_after_success(self):
        FrozenDateTime.current = (2025, 2, 28, 8, 30)
        birthday_channel_id = family_module.BIRTHDAY_LIST_CHANNEL_ID
        general_channel_id = family_module.GENERAL_CHANNEL_ID
        birthday_channel = FakeChannel(
            birthday_channel_id,
            [
                FakeMessage(1, "Alice - 02/28"),
                FakeMessage(2, "Bob - 03/14"),
            ],
        )
        general_channel = FailOnceChannel(general_channel_id, fail_on_call=2)
        bot = FakeBot(
            {
                birthday_channel_id: birthday_channel,
                general_channel_id: general_channel,
            }
        )
        cog = FamilyCog(bot)

        with tempfile.TemporaryDirectory() as state_dir:
            state_path = Path(state_dir) / "bday_state.json"
            with (
                patch.object(family_module, "BOT_STATE_DIR", Path(state_dir)),
                patch.object(family_module.datetime, "datetime", FrozenDateTime),
                patch.object(
                    family_module,
                    "report_scheduled_task_failure",
                    new_callable=AsyncMock,
                ) as report_failure,
            ):
                await FamilyCog.birthday_reminder.coro(cog)
                self.assertFalse(state_path.exists())

                FrozenDateTime.current = (2025, 2, 28, 8, 31)
                await FamilyCog.birthday_reminder.coro(cog)
                self.assertTrue(state_path.exists())

        report_failure.assert_awaited_once()
        self.assertEqual(len(general_channel.sent), 3)
        self.assertIn("Alice", general_channel.sent[0][0])
        self.assertIn("Alice", general_channel.sent[1][0])
        self.assertIn("Bob", general_channel.sent[2][0])

    async def test_state_io_failures_are_reported_and_do_not_repeat_cycle(self):
        FrozenDateTime.current = (2025, 2, 28, 8, 30)
        birthday_channel_id = family_module.BIRTHDAY_LIST_CHANNEL_ID
        general_channel_id = family_module.GENERAL_CHANNEL_ID
        birthday_channel = FakeChannel(
            birthday_channel_id,
            [FakeMessage(1, "Alice - 02/28")],
        )
        general_channel = FakeChannel(general_channel_id)
        bot = FakeBot(
            {
                birthday_channel_id: birthday_channel,
                general_channel_id: general_channel,
            }
        )
        cog = FamilyCog(bot)
        state_error = OSError("state file unavailable")

        with (
            patch.object(family_module.datetime, "datetime", FrozenDateTime),
            patch.object(
                family_module,
                "_save_birthday_state",
                side_effect=state_error,
            ),
            patch.object(
                family_module,
                "report_scheduled_task_failure",
                new_callable=AsyncMock,
            ) as report_failure,
        ):
            await FamilyCog.birthday_reminder.coro(cog)
            await FamilyCog.birthday_reminder.coro(cog)

        report_failure.assert_awaited_once_with(
            bot,
            "Birthday reminder state",
            state_error,
        )
        self.assertEqual(len(general_channel.sent), 1)

    async def test_state_load_failure_is_reported_without_sending(self):
        FrozenDateTime.current = (2025, 2, 28, 8, 30)
        birthday_channel_id = family_module.BIRTHDAY_LIST_CHANNEL_ID
        general_channel_id = family_module.GENERAL_CHANNEL_ID
        birthday_channel = FakeChannel(
            birthday_channel_id,
            [FakeMessage(1, "Alice - 02/28")],
        )
        general_channel = FakeChannel(general_channel_id)
        bot = FakeBot(
            {
                birthday_channel_id: birthday_channel,
                general_channel_id: general_channel,
            }
        )
        state_error = OSError("state file unavailable")

        with (
            patch.object(family_module.datetime, "datetime", FrozenDateTime),
            patch.object(
                family_module,
                "_load_birthday_state",
                side_effect=state_error,
            ),
            patch.object(
                family_module,
                "report_scheduled_task_failure",
                new_callable=AsyncMock,
            ) as report_failure,
        ):
            await FamilyCog.birthday_reminder.coro(FamilyCog(bot))

        report_failure.assert_awaited_once_with(
            bot,
            "Birthday reminder state",
            state_error,
        )
        self.assertEqual(general_channel.sent, [])

    async def test_setme_replaces_plain_name_without_removing_other_entries(self):
        birthday_channel_id = family_module.BIRTHDAY_LIST_CHANNEL_ID
        general_channel_id = family_module.GENERAL_CHANNEL_ID
        old_message = FakeMessage(
            1,
            "Alice - 03/04\nBob - 04/05",
        )
        birthday_channel = FakeChannel(birthday_channel_id, [old_message])
        bot = FakeBot(
            {
                birthday_channel_id: birthday_channel,
                general_channel_id: FakeChannel(general_channel_id),
            }
        )
        cog = FamilyCog(bot)
        interaction = FakeInteraction()

        await FamilyCog.set_birthday.callback(cog, interaction, "04/23")

        self.assertIsNone(birthday_channel.history_limit)
        self.assertEqual(
            birthday_channel.sent[0][0],
            "<@42> - 04/23",
        )
        self.assertEqual(old_message.content, "Bob - 04/05")
        self.assertIn("saved as **04/23**", interaction.messages[-1][0])

    async def test_setme_preserves_other_lines_in_a_shared_user_message(self):
        birthday_channel_id = family_module.BIRTHDAY_LIST_CHANNEL_ID
        general_channel_id = family_module.GENERAL_CHANNEL_ID
        old_message = FakeMessage(
            1,
            "Alice - 03/04\nBob - 04/05",
            author_id=77,
        )
        birthday_channel = FakeChannel(birthday_channel_id, [old_message])
        bot = FakeBot(
            {
                birthday_channel_id: birthday_channel,
                general_channel_id: FakeChannel(general_channel_id),
            }
        )
        cog = FamilyCog(bot)
        interaction = FakeInteraction()

        await FamilyCog.set_birthday.callback(cog, interaction, "04/23")

        self.assertTrue(old_message.deleted)
        self.assertIn(
            "Bob - 04/05",
            [content for content, _ in birthday_channel.sent],
        )
        self.assertIn(
            "<@42> - 04/23",
            [content for content, _ in birthday_channel.sent],
        )

    async def test_list_sorts_by_next_occurrence(self):
        FrozenDateTime.current = (2025, 2, 28, 8, 30)
        birthday_channel_id = family_module.BIRTHDAY_LIST_CHANNEL_ID
        general_channel_id = family_module.GENERAL_CHANNEL_ID
        birthday_channel = FakeChannel(
            birthday_channel_id,
            [
                FakeMessage(1, "Alice - 01/01"),
                FakeMessage(2, "Bob - 12/01"),
                FakeMessage(3, "Carol - 02/29"),
            ],
        )
        cog = FamilyCog(
            FakeBot(
                {
                    birthday_channel_id: birthday_channel,
                    general_channel_id: FakeChannel(general_channel_id),
                }
            )
        )
        interaction = FakeInteraction()

        with patch.object(family_module.datetime, "datetime", FrozenDateTime):
            await FamilyCog.list_birthdays.callback(cog, interaction)

        output = interaction.messages[-1][0]
        self.assertLess(output.index("Carol"), output.index("Bob"))
        self.assertLess(output.index("Bob"), output.index("Alice"))

    async def test_february_29_reminder_is_non_pinging(self):
        FrozenDateTime.current = (2025, 2, 28, 8, 30)
        birthday_channel_id = family_module.BIRTHDAY_LIST_CHANNEL_ID
        general_channel_id = family_module.GENERAL_CHANNEL_ID
        mentioned_user = SimpleNamespace(id=42, display_name="Birthday Person")
        birthday_channel = FakeChannel(
            birthday_channel_id,
            [
                FakeMessage(
                    1,
                    "<@42> - 02/29",
                    mentions=[mentioned_user],
                ),
                FakeMessage(2, "Alice - 03/14"),
            ],
        )
        birthday_channel.members[42] = SimpleNamespace(
            display_name="Server Nickname",
        )
        general_channel = FakeChannel(general_channel_id)
        cog = FamilyCog(
            FakeBot(
                {
                    birthday_channel_id: birthday_channel,
                    general_channel_id: general_channel,
                }
            )
        )

        with patch.object(family_module.datetime, "datetime", FrozenDateTime):
            with tempfile.TemporaryDirectory() as state_dir:
                with patch.object(
                    family_module,
                    "BOT_STATE_DIR",
                    Path(state_dir),
                ):
                    await FamilyCog.birthday_reminder.coro(cog)

        self.assertEqual(len(general_channel.sent), 2)
        self.assertIn(
            "**Server Nickname**",
            general_channel.sent[0][0],
        )
        self.assertIn(
            general_channel.sent[0][0].splitlines()[-1],
            family_module.BIRTHDAY_GIFS,
        )
        self.assertIn("Alice", general_channel.sent[1][0])
        self.assertIn("03/14", general_channel.sent[1][0])
        self.assertEqual(
            repr(general_channel.sent[0][1]["allowed_mentions"]),
            repr(discord.AllowedMentions.none()),
        )

        ctx = FakeContext()
        sample_gif = family_module.BIRTHDAY_GIFS[0]
        with (
            patch.object(family_module.datetime, "datetime", FrozenDateTime),
            patch.object(family_module.random, "choice", return_value=sample_gif),
        ):
            await FamilyCog.test_birthdays.callback(cog, ctx)
        real_preview = ctx.messages[-2][0]
        sample_preview = ctx.messages[-1][0]
        self.assertIn("Server Nickname", real_preview)
        self.assertIn("Heads up", real_preview)
        self.assertIn("03/14", real_preview)
        self.assertIn(sample_gif, real_preview)
        self.assertIn("[SAMPLE DRY RUN]", sample_preview)
        self.assertIn(sample_gif, sample_preview)
        self.assertIn("**Alex**", sample_preview)

    async def test_test_always_includes_dry_run_when_no_birthdays_match(self):
        FrozenDateTime.current = (2025, 2, 28, 8, 30)
        birthday_channel_id = family_module.BIRTHDAY_LIST_CHANNEL_ID
        general_channel_id = family_module.GENERAL_CHANNEL_ID
        birthday_channel = FakeChannel(birthday_channel_id)
        cog = FamilyCog(
            FakeBot(
                {
                    birthday_channel_id: birthday_channel,
                    general_channel_id: FakeChannel(general_channel_id),
                }
            )
        )
        ctx = FakeContext()
        sample_gif = family_module.BIRTHDAY_GIFS[0]

        with (
            patch.object(family_module.datetime, "datetime", FrozenDateTime),
            patch.object(family_module.random, "choice", return_value=sample_gif),
        ):
            await FamilyCog.test_birthdays.callback(cog, ctx)

        self.assertIn("No birthdays found", ctx.messages[0][0])
        sample_preview = ctx.messages[-1][0]
        self.assertIn("[SAMPLE DRY RUN]", sample_preview)
        self.assertIn("Happy Birthday to **Alex**", sample_preview)
        self.assertIn(sample_gif, sample_preview)
        self.assertIn("Heads up! **Alex**", sample_preview)

    async def test_list_uses_server_nickname_for_mentioned_members(self):
        FrozenDateTime.current = (2025, 2, 28, 8, 30)
        birthday_channel_id = family_module.BIRTHDAY_LIST_CHANNEL_ID
        general_channel_id = family_module.GENERAL_CHANNEL_ID
        birthday_channel = FakeChannel(
            birthday_channel_id,
            [
                FakeMessage(
                    1,
                    "<@42> - 12/01",
                    mentions=[SimpleNamespace(id=42, display_name="Global Name")],
                ),
            ],
        )
        birthday_channel.members[42] = SimpleNamespace(
            display_name="Server Nickname",
        )
        cog = FamilyCog(
            FakeBot(
                {
                    birthday_channel_id: birthday_channel,
                    general_channel_id: FakeChannel(general_channel_id),
                }
            )
        )
        interaction = FakeInteraction()

        with patch.object(family_module.datetime, "datetime", FrozenDateTime):
            await FamilyCog.list_birthdays.callback(cog, interaction)

        self.assertIn("Server Nickname", interaction.messages[-1][0])
        self.assertNotIn("Global Name", interaction.messages[-1][0])
        self.assertEqual(birthday_channel.fetch_member_calls, [])

    async def test_list_fetches_server_member_when_cache_misses(self):
        FrozenDateTime.current = (2025, 2, 28, 8, 30)
        birthday_channel_id = family_module.BIRTHDAY_LIST_CHANNEL_ID
        general_channel_id = family_module.GENERAL_CHANNEL_ID
        birthday_channel = FakeChannel(
            birthday_channel_id,
            [
                FakeMessage(
                    1,
                    "<@42> - 12/01",
                    mentions=[SimpleNamespace(id=42, display_name="Global Name")],
                ),
            ],
        )
        birthday_channel.fetch_members[42] = SimpleNamespace(
            display_name="Fetched Server Nickname",
        )
        cog = FamilyCog(
            FakeBot(
                {
                    birthday_channel_id: birthday_channel,
                    general_channel_id: FakeChannel(general_channel_id),
                }
            )
        )
        interaction = FakeInteraction()

        with patch.object(family_module.datetime, "datetime", FrozenDateTime):
            await FamilyCog.list_birthdays.callback(cog, interaction)

        self.assertIn("Fetched Server Nickname", interaction.messages[-1][0])
        self.assertNotIn("Global Name", interaction.messages[-1][0])
        self.assertEqual(birthday_channel.fetch_member_calls, [42])

    async def test_missing_guild_falls_back_to_user_display_name(self):
        cog = FamilyCog(FakeBot({}))
        entry = BirthdayEntry(12, 1, "Old Mention Name", user_id=42)

        self.assertEqual(await cog._entry_name(entry), "User42")

    async def test_two_week_heads_up_observes_february_29(self):
        FrozenDateTime.current = (2025, 2, 14, 8, 30)
        birthday_channel_id = family_module.BIRTHDAY_LIST_CHANNEL_ID
        general_channel_id = family_module.GENERAL_CHANNEL_ID
        birthday_channel = FakeChannel(
            birthday_channel_id,
            [FakeMessage(1, "Leap Birthday - 02/29")],
        )
        general_channel = FakeChannel(general_channel_id)
        cog = FamilyCog(
            FakeBot(
                {
                    birthday_channel_id: birthday_channel,
                    general_channel_id: general_channel,
                }
            )
        )

        with patch.object(family_module.datetime, "datetime", FrozenDateTime):
            with tempfile.TemporaryDirectory() as state_dir:
                with patch.object(
                    family_module,
                    "BOT_STATE_DIR",
                    Path(state_dir),
                ):
                    await FamilyCog.birthday_reminder.coro(cog)

        self.assertEqual(len(general_channel.sent), 1)
        self.assertIn("Heads up", general_channel.sent[0][0])
        self.assertIn("02/29", general_channel.sent[0][0])


if __name__ == "__main__":
    unittest.main()
