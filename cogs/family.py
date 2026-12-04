"""Family utilities, including opt-in birthday reminders."""

import calendar
import datetime
import json
import logging
import os
import random
import re
import tempfile
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands, tasks

from core.admin import report_scheduled_task_failure
from core.config import (
    ADMIN_ROLE_ID,
    BIRTHDAY_LIST_CHANNEL_ID,
    BOT_STATE_DIR,
    GENERAL_CHANNEL_ID,
    NEW_YORK_TZ,
)
from core.interactions import send_interaction_message
from services.birthdays import BirthdayEntry, parse_birthday_entries


logger = logging.getLogger(__name__)
_DATE_INPUT_PATTERN = re.compile(r"^(\d{1,2})[/-](\d{1,2})$")

# Add more direct .gif URLs here to expand the birthday rotation.
BIRTHDAY_GIFS = [
    "https://media1.tenor.com/m/zID0voNWZeMAAAAC/the-office-its-your-birthday-period-happy-birthday.gif",
    "https://media.tenor.com/oh2jVo_lP48AAAAM/steve-carrell-happy-birthday.gif",
    "https://media.tenor.com/G3H0TWklcv0AAAAM/parks-and-rec-nick-offerman.gif",
    "https://media.tenor.com/TREaEuasPx4AAAAM/happy-birthday-spongebob.gif",
    "https://media.tenor.com/0SOQhf25VLsAAAAM/spongebob-squarepants-nickelodeon.gif",
    "https://media.tenor.com/X185VU8GGAUAAAAM/everybody-dance-now-speaker.gif",
    "https://media.tenor.com/4U0EMvNU1iQAAAAM/cat-cool.gif",
    "https://media.tenor.com/dvWMEVj2W60AAAAM/happy-birthday-goats.gif",
    "https://media.tenor.com/OV_-iVw0048AAAAM/yay-birthday.gif",
    "https://media.tenor.com/34rn7EldmxIAAAAM/ron-swanson.gif",
]


def _load_birthday_state() -> Optional[datetime.date]:
    os.makedirs(BOT_STATE_DIR, exist_ok=True)
    state_path = BOT_STATE_DIR / "bday_state.json"
    try:
        with state_path.open(encoding="utf-8") as state_file:
            state = json.load(state_file)
    except FileNotFoundError:
        return None

    if not isinstance(state, dict):
        raise ValueError("Birthday reminder state must be a JSON object.")

    last_sent_date = state.get("last_sent_date")
    if not isinstance(last_sent_date, str):
        raise ValueError("Birthday reminder state has no valid last_sent_date.")

    try:
        parsed_date = datetime.date.fromisoformat(last_sent_date)
    except ValueError as error:
        raise ValueError(
            "Birthday reminder state has an invalid last_sent_date."
        ) from error

    if parsed_date.isoformat() != last_sent_date:
        raise ValueError("Birthday reminder date must use YYYY-MM-DD format.")

    return parsed_date


def _save_birthday_state(last_sent_date: datetime.date) -> None:
    state_dir = BOT_STATE_DIR
    state_path = state_dir / "bday_state.json"
    os.makedirs(state_dir, exist_ok=True)
    temporary_path = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=state_dir,
            prefix=".bday_state.",
            suffix=".tmp",
            delete=False,
        ) as state_file:
            temporary_path = state_file.name
            json.dump(
                {"last_sent_date": last_sent_date.isoformat()},
                state_file,
            )
            state_file.write("\n")
            state_file.flush()
            os.fsync(state_file.fileno())

        os.replace(temporary_path, state_path)
    finally:
        if temporary_path and os.path.exists(temporary_path):
            try:
                os.unlink(temporary_path)
            except OSError:
                logger.exception(
                    "Could not remove temporary birthday state file"
                )


def _parse_birthday_date(value):
    match = _DATE_INPUT_PATTERN.fullmatch(value.strip())
    if not match:
        return None

    month, day = map(int, match.groups())
    try:
        datetime.date(2000, month, day)
    except ValueError:
        return None

    return month, day


def _birthday_occurrence(entry: BirthdayEntry, year: int) -> datetime.date:
    day = entry.day
    if entry.month == 2 and day == 29 and not calendar.isleap(year):
        day = 28
    return datetime.date(year, entry.month, day)


class FamilyCog(commands.Cog):
    birthday = app_commands.Group(
        name="bday",
        description="Manage opt-in birthday reminders.",
    )

    def __init__(self, bot):
        self.bot = bot
        self._last_reminder_date: Optional[datetime.date] = None

    def cog_unload(self):
        self.birthday_reminder.cancel()

    async def _get_channel(self, channel_id):
        channel = self.bot.get_channel(channel_id)
        if channel is None:
            channel = await self.bot.fetch_channel(channel_id)
        return channel

    async def _read_birthday_entries(self):
        channel = await self._get_channel(BIRTHDAY_LIST_CHANNEL_ID)
        messages = [
            message async for message in channel.history(limit=None)
        ]
        return channel, messages, parse_birthday_entries(messages)

    async def _entry_name(self, entry, guild=None):
        if entry.user_id is None:
            return entry.name

        member = guild.get_member(entry.user_id) if guild else None
        if member is None and guild is not None:
            try:
                member = await guild.fetch_member(entry.user_id)
            except (discord.NotFound, discord.HTTPException):
                member = None
        if member is not None:
            return member.display_name
        user = self.bot.get_user(entry.user_id)
        if user is not None:
            display_name = getattr(user, "display_name", None) or user.name
            if display_name:
                return display_name
        if entry.name and not entry.name.startswith("<@"):
            return entry.name
        return f"Member {entry.user_id}"

    @staticmethod
    def _matches_birthday_date(entry, target_date):
        if (entry.month, entry.day) == (target_date.month, target_date.day):
            return True
        return (
            entry.month == 2
            and entry.day == 29
            and target_date.month == 2
            and target_date.day == 28
            and not calendar.isleap(target_date.year)
        )

    async def _remove_user_entries(self, channel, messages, user_id, user_names):
        removed = 0
        bot_user_id = getattr(self.bot.user, "id", None)

        for message in messages:
            entries = [
                entry
                for entry in parse_birthday_entries([message])
                if entry.user_id == user_id
                or (
                    entry.user_id is None
                    and entry.name.casefold() in user_names
                )
            ]
            if not entries:
                continue

            removed_lines = {entry.source_line for entry in entries}
            remaining_lines = [
                line
                for line in message.content.splitlines()
                if line not in removed_lines
            ]
            remaining_content = "\n".join(remaining_lines)

            if not remaining_content.strip():
                await message.delete()
            elif getattr(getattr(message, "author", None), "id", None) == bot_user_id:
                await message.edit(content=remaining_content)
            else:
                if getattr(message, "attachments", ()) or getattr(
                    message, "embeds", ()
                ):
                    raise RuntimeError(
                        "Cannot safely replace a birthday message with attachments or embeds."
                    )
                await channel.send(
                    remaining_content,
                    allowed_mentions=discord.AllowedMentions.none(),
                )
                await message.delete()
            removed += 1

        return removed

    @tasks.loop(seconds=60)
    async def birthday_reminder(self):
        now = datetime.datetime.now(NEW_YORK_TZ)
        today = now.date()
        if (now.hour, now.minute) < (8, 30):
            return

        if self._last_reminder_date == today:
            return

        try:
            last_sent_date = _load_birthday_state()
        except Exception as error:
            await report_scheduled_task_failure(
                self.bot,
                "Birthday reminder state",
                error,
            )
            return

        if last_sent_date == today:
            self._last_reminder_date = today
            return

        try:
            birthday_channel, _, entries = await self._read_birthday_entries()
            two_week_date = today + datetime.timedelta(days=14)
            todays_birthdays = [
                entry
                for entry in entries
                if self._matches_birthday_date(entry, today)
            ]
            upcoming_birthdays = [
                entry
                for entry in entries
                if self._matches_birthday_date(entry, two_week_date)
            ]

            if todays_birthdays or upcoming_birthdays:
                general_channel = await self._get_channel(GENERAL_CHANNEL_ID)
                for entry in todays_birthdays:
                    name = await self._entry_name(entry, birthday_channel.guild)
                    gif_url = random.choice(BIRTHDAY_GIFS)
                    await general_channel.send(
                        f"🎂 Happy Birthday to **{name}**! "
                        f"Wishing you a fantastic day! 🎉\n{gif_url}",
                        allowed_mentions=discord.AllowedMentions.none(),
                    )
                for entry in upcoming_birthdays:
                    name = await self._entry_name(entry, birthday_channel.guild)
                    await general_channel.send(
                        f"📅 Heads up! **{name}**'s birthday is coming up in "
                        f"2 weeks ({entry.month:02d}/{entry.day:02d})!",
                        allowed_mentions=discord.AllowedMentions.none(),
                    )

        except Exception as error:
            await report_scheduled_task_failure(
                self.bot,
                "Birthday reminder",
                error,
            )
            return

        self._last_reminder_date = today
        try:
            _save_birthday_state(today)
        except Exception as error:
            await report_scheduled_task_failure(
                self.bot,
                "Birthday reminder state",
                error,
            )

    @birthday.command(
        name="setme",
        description="Opt in to a birthday reminder or update your date.",
    )
    @app_commands.describe(date_text="Birthday date in MM/DD format")
    async def set_birthday(
        self,
        interaction: discord.Interaction,
        date_text: str,
    ):
        """Opt in by adding or updating your birthday."""
        parsed_date = _parse_birthday_date(date_text)
        if parsed_date is None:
            await send_interaction_message(
                interaction,
                "Enter a valid birthday as MM/DD, for example `04/23`.",
                ephemeral=True,
            )
            return

        month, day = parsed_date
        user = interaction.user
        user_names = {
            name.strip().casefold()
            for name in (
                getattr(user, "display_name", ""),
                getattr(user, "name", ""),
            )
            if name
        }
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            channel, messages, _ = await self._read_birthday_entries()
            await channel.send(
                f"<@{user.id}> - {month:02d}/{day:02d}",
                allowed_mentions=discord.AllowedMentions.none(),
            )
            try:
                await self._remove_user_entries(
                    channel,
                    messages,
                    user.id,
                    user_names,
                )
            except Exception:
                await send_interaction_message(
                    interaction,
                    "Your birthday was saved, but an older entry could not be "
                    "removed. Please ask an admin to check the birthday channel "
                    "and the bot's message permissions.",
                    ephemeral=True,
                )
                logger.exception("Error replacing birthday entry")
                return

            await send_interaction_message(
                interaction,
                f"Your birthday is saved as **{month:02d}/{day:02d}**.",
                ephemeral=True,
            )
        except Exception:
            logger.exception("Error saving birthday")
            await send_interaction_message(
                interaction,
                "Failed to save your birthday. Check bot logs.",
                ephemeral=True,
            )

    @birthday.command(
        name="removeme",
        description="Remove your birthday entry.",
    )
    async def remove_birthday(self, interaction: discord.Interaction):
        """Remove your birthday entry."""
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            channel, messages, _ = await self._read_birthday_entries()
            user = interaction.user
            user_names = {
                name.strip().casefold()
                for name in (
                    getattr(user, "display_name", ""),
                    getattr(user, "name", ""),
                )
                if name
            }
            removed = await self._remove_user_entries(
                channel,
                messages,
                user.id,
                user_names,
            )
            if removed:
                await send_interaction_message(
                    interaction,
                    "Your birthday entry has been removed.",
                    ephemeral=True,
                )
            else:
                await send_interaction_message(
                    interaction,
                    "No birthday entry was found for you.",
                    ephemeral=True,
                )
        except Exception:
            logger.exception("Error removing birthday")
            await send_interaction_message(
                interaction,
                "Failed to remove your birthday. Check bot logs.",
                ephemeral=True,
            )

    @birthday.command(
        name="list",
        description="View upcoming birthdays.",
    )
    async def list_birthdays(self, interaction: discord.Interaction):
        """List birthdays in order of their next occurrence."""
        await interaction.response.defer(thinking=True)
        try:
            birthday_channel, _, entries = await self._read_birthday_entries()
            today = datetime.datetime.now(NEW_YORK_TZ).date()
            upcoming = []
            for entry in entries:
                occurrence = _birthday_occurrence(entry, today.year)
                if occurrence < today:
                    occurrence = _birthday_occurrence(entry, today.year + 1)
                upcoming.append((occurrence, entry))
            upcoming.sort(key=lambda item: item[0])

            if not upcoming:
                await send_interaction_message(
                    interaction,
                    "No birthdays are listed yet.",
                )
                return

            guild = interaction.guild or birthday_channel.guild
            lines = []
            for _, entry in upcoming:
                name = await self._entry_name(entry, guild)
                lines.append(
                    f"• **{name}** — {entry.month:02d}/{entry.day:02d}"
                )
            await send_interaction_message(
                interaction,
                "🎂 **Upcoming birthdays**\n" + "\n".join(lines),
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except Exception:
            logger.exception("Error listing birthdays")
            await send_interaction_message(
                interaction,
                "Failed to read the birthday list. Check bot logs.",
            )

    @commands.command(name="test_bday")
    @commands.has_role(ADMIN_ROLE_ID)
    async def test_birthdays(self, ctx):
        """Preview today's birthday reminder in the current channel."""
        try:
            birthday_channel, _, entries = await self._read_birthday_entries()
            now = datetime.datetime.now(NEW_YORK_TZ)
            two_week_date = now.date() + datetime.timedelta(days=14)
            todays_birthdays = [
                entry
                for entry in entries
                if self._matches_birthday_date(entry, now.date())
            ]
            upcoming_birthdays = [
                entry
                for entry in entries
                if self._matches_birthday_date(entry, two_week_date)
            ]
            if not todays_birthdays and not upcoming_birthdays:
                await ctx.send(
                    f"No birthdays found for {now:%B %d} or in 14 days; "
                    "no reminder would be posted.",
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            else:
                guild = getattr(ctx, "guild", None) or birthday_channel.guild
                messages = []
                for entry in todays_birthdays:
                    name = await self._entry_name(entry, guild)
                    messages.append(
                        f"🎂 Happy Birthday to **{name}**! "
                        f"Wishing you a fantastic day! 🎉\n"
                        f"{random.choice(BIRTHDAY_GIFS)}"
                    )
                for entry in upcoming_birthdays:
                    name = await self._entry_name(entry, guild)
                    messages.append(
                        f"📅 Heads up! **{name}**'s birthday is coming up in "
                        f"2 weeks ({entry.month:02d}/{entry.day:02d})!"
                    )
                await ctx.send(
                    "Birthday reminder preview:\n" + "\n".join(messages),
                    allowed_mentions=discord.AllowedMentions.none(),
                )

            sample_gif = random.choice(BIRTHDAY_GIFS)
            sample_preview = (
                "[SAMPLE DRY RUN]\n"
                "🎂 Happy Birthday to **Alex**! "
                f"Wishing you a fantastic day! 🎉\n{sample_gif}\n"
                f"📅 Heads up! **Alex**'s birthday is coming up in 2 weeks "
                f"({two_week_date:%m/%d})!"
            )
            await ctx.send(
                sample_preview,
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except Exception:
            await ctx.send("Failed to preview birthdays. Check bot logs.")
            logger.exception("Error testing birthdays")

    @commands.Cog.listener()
    async def on_ready(self):
        if not self.birthday_reminder.is_running():
            self.birthday_reminder.start()


async def setup(bot):
    await bot.add_cog(FamilyCog(bot))
