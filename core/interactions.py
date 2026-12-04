"""Helpers for responding to Discord application commands."""

import discord


async def send_interaction_message(
    interaction: discord.Interaction,
    content: str,
    **kwargs,
):
    kwargs.setdefault("allowed_mentions", discord.AllowedMentions.none())
    if interaction.response.is_done():
        return await interaction.followup.send(content, **kwargs)
    return await interaction.response.send_message(content, **kwargs)
