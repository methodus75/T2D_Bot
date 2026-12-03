"""Application entry point for the T2D fantasy football bot."""

import asyncio
import logging

from core.bot import T2DBot
from core.config import DISCORD_TOKEN
from services.espn import create_league


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)


async def main() -> None:
    bot = T2DBot(create_league())
    async with bot:
        await bot.start(DISCORD_TOKEN)


if __name__ == "__main__":
    asyncio.run(main())
