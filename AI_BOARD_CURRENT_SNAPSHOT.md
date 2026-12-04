# T2D Bot — AI Board Current-State Snapshot

**Snapshot date:** 2026-12-03  
**Code revision:** `51f472e`

This document records the bot's implemented behavior for an AI Board review.
It is a description of the current code, not approval for additional work.
When earlier Board materials differ on what is implemented, use this snapshot
for the code state at the revision above. Do not treat exploratory ideas as
committed features.

## Product and runtime

- The bot serves a family Discord server and an ESPN fantasy football league.
- It is a Python application using `discord.py`. `bot.py` starts the client;
  `core/bot.py` loads the cogs and synchronizes application commands to the
  configured Discord guild.
- `cogs/` contains Discord commands and scheduled jobs; `services/` contains
  birthday parsing and ESPN/fantasy logic; `core/` contains bot setup,
  configuration, interaction helpers, and admin alerts.
- The bot requests Discord's privileged `message_content` and `members`
  intents. Prefix admin commands still require message content; birthday
  features use guild-member lookups. The corresponding intents must be enabled
  in the Discord Developer Portal.
- The Discord token and ESPN credentials are read from `DISCORD_TOKEN`,
  `ESPN_S2`, and `SWID` environment variables. Do not put their values, or
  private channel/role identifiers, into Board materials.
- Shared channel/role IDs and the ESPN league ID/year are configured as
  constants in `core/config.py`. The configured league year is 2026.

## Member-facing commands

| Command | Current behavior |
| --- | --- |
| `/help` | Lists member-facing slash commands and notes the restricted admin prefix-command groups. |
| `/bday setme <date_text>` | Opts in or updates a birthday using month/day input. |
| `/bday removeme` | Removes the caller's birthday entry. |
| `/bday list` | Lists birthdays by their next occurrence. |
| `/fantasy standings` | Refreshes and displays current ESPN league standings. |
| `/fantasy matchups` | Displays current-week matchups and scores. |
| `/fantasy waivers` | Lists up to ten available players. |
| `/fantasy seasonawards [through_week]` | Calculates season awards through a completed week, up to Week 14. |

Slash-command responses suppress user, role, and everyone mentions by default.
There is no standalone `/ping` or health-diagnostic command.

## Birthdays

- Birthday entry messages in the configured birthday channel are the source of
  truth; there is no separate database. Entries need only month and day.
- The birthday commands read the channel's full message history. Members may
  opt in, update, and remove their entries.
- Reminders run at 8:30 AM America/New_York. The bot posts a birthday greeting
  on the date and a 14-day heads-up. February 29 birthdays are observed on
  February 28 in non-leap years.
- Birthday posts suppress mentions and day-of greetings include a randomly
  selected Tenor GIF. Member names are resolved from the guild where possible.
- Admin-only `!test_bday` previews matching real entries and also sends a
  separate sample dry-run message.
- The reminder's sent-today marker is in memory. A restart or missed scheduled
  check can result in a missed or duplicate reminder; delivery is not backed
  by durable job state.

## Fantasy football

- Fantasy data comes from `espn_api.football.League`, using the configured
  league ID, year, and environment credentials.
- Automated recaps run Tuesday at 8:00 AM America/New_York and stop after
  Week 14. The recap-week calculation is anchored to September 15, 2026;
  season awards and recap text also label the season as 2026. A season rollover
  requires coordinated review of these year-specific values.
- Scheduled and forced recaps intentionally mention the configured recap role.
- Admin-only `!test_recap [week]` previews a recap; `!force_recap` posts one to
  the configured recap channel.
- The bot has no Discord-member-to-ESPN-team mapping or personalized team
  features.

## Admin and operations

- Prefix commands `!test` and `!force` list the available admin commands.
  Admin test/force commands require the configured admin role.
- `!test_admin` checks delivery to the configured admin channel and must be
  invoked from that channel. It does not run a scheduled task.
- Scheduled birthday-reminder and Tuesday-recap exceptions are written to the
  Python process logs with exception details. The bot also attempts an
  admin-channel alert that names the failed task but omits exception details.
  Repeated alerts for a task are throttled to one attempt per hour in process
  memory. Failed alert delivery is logged.
- A monthly admin check-in is scheduled for the first day of each month at
  9:00 AM America/New_York. It is not a durable catch-up reminder.
- Routine successful scheduled runs are not posted to the admin channel.
  Startup is logged; there is no dedicated shutdown notification or health
  monitor in the code.
- The owner reports that an admin channel was created for the owner and bot.
  Its live permissions and successful delivery must still be verified in
  Discord; the repository alone cannot confirm them. The service logs'
  destination and retention also depend on deployment configuration.

## Constraints and review considerations

- Scheduled jobs and alert throttling rely on process memory, not durable
  scheduling or incident state.
- Birthday history is a simple source of truth at current scale, but reading
  all messages for operations may become slower as the channel grows.
- League year, recap anchor, and award labels are season-specific and need
  coordinated maintenance.
- The repository includes focused unit tests for birthday behavior, admin
  alerts/permissions, and help/command registration. Those tests do not verify
  live Discord permissions, channel delivery, ESPN availability, or deployment
  log retention.
- The project brief identifies Oracle Cloud Ubuntu with systemd as the
  deployment environment; confirm the service unit and log routing before
  making operational recommendations that depend on them.

## Code reference

- `bot.py` — process entry point and logging setup
- `core/bot.py` — intents, extension loading, and slash-command sync
- `core/config.py` — environment credentials and shared IDs/settings
- `core/admin.py` — admin-channel delivery and scheduled-failure alerts
- `cogs/admin.py` — admin test commands and monthly check-in
- `cogs/family.py`, `services/birthdays.py` — birthday commands, reminders,
  and parsing
- `cogs/fantasy.py`, `services/espn.py`, `services/fantasy.py` — league
  commands, ESPN access, recaps, and awards
- `cogs/general.py` — `/help`
- `tests/` — focused automated tests
