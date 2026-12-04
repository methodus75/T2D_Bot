"""Helpers for admin-channel messages and scheduled-task alerts."""

import logging
import time

import discord

from core.config import ADMIN_CHANNEL_ID


logger = logging.getLogger(__name__)
_ADMIN_ALERT_COOLDOWN_SECONDS = 60 * 60
_last_admin_alert_attempts: dict[str, float] = {}


async def send_admin_message(bot: discord.Client, content: str) -> None:
    channel = bot.get_channel(ADMIN_CHANNEL_ID)
    if channel is None:
        channel = await bot.fetch_channel(ADMIN_CHANNEL_ID)

    await channel.send(
        content,
        allowed_mentions=discord.AllowedMentions.none(),
    )


async def report_scheduled_task_failure(
    bot: discord.Client,
    task_name: str,
    error: Exception,
) -> None:
    logger.error(
        "Scheduled task '%s' failed",
        task_name,
        exc_info=(type(error), error, error.__traceback__),
    )

    now = time.monotonic()
    last_attempt = _last_admin_alert_attempts.get(task_name)
    if (
        last_attempt is not None
        and now - last_attempt < _ADMIN_ALERT_COOLDOWN_SECONDS
    ):
        return

    _last_admin_alert_attempts[task_name] = now
    try:
        await send_admin_message(
            bot,
            f"⚠️ Scheduled task **{task_name}** failed. "
            "Check the service logs for details.",
        )
    except discord.HTTPException:
        logger.exception(
            "Could not deliver the admin alert for scheduled task '%s'",
            task_name,
        )


async def report_stale_league_year_warning(
    bot: discord.Client,
    runtime_year: int,
    league_year: int,
) -> None:
    logger.warning(
        "Configured ESPN league year %d is behind runtime year %d",
        league_year,
        runtime_year,
    )
    try:
        await send_admin_message(
            bot,
            "⚠️ Fantasy season configuration may be stale: the configured "
            f"league year is {league_year}, but the current year is "
            f"{runtime_year}. Review LEAGUE_YEAR and "
            "RECAP_SEASON_ANCHOR before the season.",
        )
    except discord.HTTPException:
        logger.exception("Could not deliver the stale league-year warning")
