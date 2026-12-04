# T2D Discord Bot — Product & Feature Blueprint

This is a living project brief for understanding the bot and shaping future
work. The current-state section describes implemented behavior; future ideas
are exploratory, not commitments or a delivery schedule.

## Product summary

The bot currently supports an ESPN fantasy football league and a family
Discord server. It provides league information, scheduled recaps, and opt-in
birthday reminders. Future work should address a real recurring need without
making the bot harder to operate or maintain.

## Current implementation

### Runtime and configuration

- Python application built with `discord.py`; `bot.py` starts the client.
- The client uses Discord slash commands for member features and the `!`
  prefix for role-restricted admin test/force commands. It loads the `fantasy`,
  `family`, `general`, and `admin` cogs.
- Slash commands are copied and synchronized to the configured `GUILD_ID`.
- Shared settings live in `core/config.py`. The bot requests Discord's
  `message_content` and `members` intents; the corresponding privileged
  intents must also be enabled in the Discord Developer Portal. The
  `message_content` intent remains necessary for the admin prefix commands.
- Slash commands are guild-synced to `GUILD_ID`. Prefix test/force commands
  require the role configured by `ADMIN_ROLE_ID`.
- Discord and ESPN credentials are read from `DISCORD_TOKEN`, `ESPN_S2`, and
  `SWID` environment variables. Never put credential values in this document
  or commit them to GitHub.
- Birthday entries are stored in the configured Discord `#birthdays` channel;
  there is no separate birthday database.

### Admin operations

- The admin channel ID is configured as `ADMIN_CHANNEL_ID`. Discord channel
  permissions currently limit access to the owner and the bot.
- Prefix commands beginning with `!test` or `!force` require the configured
  admin role ID. `!test` and `!force` list their respective commands.
- `!test_admin` checks admin-channel delivery, `!test_bday` previews birthday
  reminders, and `!test_recap [week]` previews a fantasy recap. `!force_recap`
  posts a recap to the configured channel.
- A monthly admin check-in is scheduled for the first day of each month at
  9:00 AM America/New_York. It prompts the owner to review whether reminders
  and admin alerts are still useful. It is not sent as a catch-up message if
  the bot is offline at the scheduled time.
- Exceptions in the birthday-reminder and Tuesday-recap background tasks are
  logged and sent to the admin channel. Repeated alerts for the same task are
  throttled to one attempt per hour. Discord alerts include the task name, not
  exception details; delivery failures are logged.
- Routine successful jobs are not posted to the admin channel. Python logs
  include command errors and scheduled-task details on the process output;
  systemd journal capture depends on the service unit's output configuration.
- Admin-channel and slash-command responses suppress user, role, and everyone
  mentions. The scheduled fantasy recap retains its intentional role mention.

### Family and general commands

- `/help` lists the member-facing `/bday` and `/fantasy` command groups.
- Discord's command picker/autocomplete exposes each group's subcommands;
  `/help` provides a consolidated text overview.
- `/bday setme <date_text>` opts a member in or updates their entry.
- `/bday removeme` removes a member's entry; `/bday list` shows upcoming
  birthdays.
- Entries retain a month and day, not a birth year. User mentions are used for
  member entries; plain-text names are also supported.
- Birthday reminders run at 8:30 AM America/New_York. The bot posts a
  celebration on the birthday and a 14-day heads-up. February 29 birthdays
  are observed on February 28 in non-leap years.
- Birthday messages resolve server members to `display_name` from the guild
  cache or by fetching the member. Day-of celebrations include a randomly
  selected, hot-linked Tenor GIF from the `BIRTHDAY_GIFS` list in
  `cogs/family.py`. If the guild member cannot be resolved, the name falls
  back to a cached user display name or stored name.
- Admin-only `!test_bday` shows matching real entries (or a no-match note) and
  separately sends a `[SAMPLE DRY RUN]` celebration and 14-day heads-up with a
  GIF.

### ESPN Fantasy Football commands

- `/fantasy standings` shows current league standings.
- `/fantasy matchups` shows the current week's matchups and scores.
- `/fantasy waivers` lists up to ten available free agents.
- `/fantasy seasonawards [through_week]` calculates seasonal awards through a
  completed week, up to Week 14.
- Automated recaps are scheduled for Tuesday at 8:00 AM America/New_York,
  mention the configured recap role, and stop after the Week 14 championship.
- Admin-only `!test_recap [week]` previews a recap. Admin-only
  `!force_recap` posts a recap to the configured channel.
- ESPN configuration currently sets league year 2026. Recap-week calculation
  is anchored to September 15, 2026, and the awards output labels the season
  as 2026. Future seasons will need this year-specific logic reviewed and
  updated.

### Project structure

- `cogs/` contains Discord commands and scheduled tasks.
- `services/` contains ESPN integration, birthday parsing, and reusable
  fantasy calculations.
- `core/` contains bot setup, shared configuration, admin alert helpers, and
  interaction response helpers.
- `tests/` contains unit tests for birthday behavior, help output, and admin
  notifications.

## Operating notes to confirm

These are project/deployment assumptions, not facts enforced by the code. Check
them before planning work that depends on them.

- Deployment is confirmed as Oracle Cloud Ubuntu with systemd. Confirm the
  service unit name and its output/journal configuration before documenting
  operational commands or log-retention behavior.
- Earlier server notes mention family members across generations, a wishlist
  thread, and static reminder channels. The bot currently manages birthdays
  and fantasy features; it does not manage wishlists.
- Discord channel and role IDs are configured in code. Keep them out of
  feature-specific logic where shared configuration already exists.

## Design principles

- Solve a specific recurring need; prefer a Discord-native feature when it
  meets the need with less custom state or maintenance.
- Keep routine member commands easy to discover. Keep administrative actions
  limited to appropriate permissions.
- Minimize personal data and retention. For birthdays, month and day are
  sufficient; do not add birth years without a clear, agreed need.
- Be deliberate with user, role, and everyone mentions. Avoid unintended
  pings, especially in scheduled messages.
- Make failures understandable and consider how an admin can recover.
- Minimize external services, dependencies, and privileged permissions.

## Ideas to explore

These are prompts for discussion, not a roadmap:

- **Holiday reminders:** What should be the trusted date source, and who can
  add or change dates?
- **Wishlist helper:** Would a thread template or setup command help while
  keeping wishlist contents in Discord?
- **Family events and RSVPs:** Are Discord scheduled events sufficient, or is
  a lightweight bot workflow actually needed?
- **Fantasy league decisions:** Would polls help, or are Discord's built-in
  polls enough?
- **Trivia and games:** What optional, family-friendly activity would people
  actually use?
- **Announcements:** Is there a recurring announcement task that needs
  assistance, and what permissions would it require?

## How to shape the next feature

Before implementation or deeper theory-crafting, establish:

1. The current manual process or problem, and who experiences it.
2. The smallest useful outcome and how members will discover it.
3. Who may use, configure, and administer it.
4. The source of truth, data collected, and retention needs.
5. Whether Discord already provides the necessary feature.
6. Required external services, privileged intents, permissions, and hosting
   changes.
7. Failure behavior, recovery steps, and focused tests.
8. Whether the idea is ready to implement, needs more discussion, or should be
   parked.

## Feature proposal template

### Feature idea

- **Problem / current process:**
- **Who benefits:**
- **Smallest useful behavior:**
- **Who can use or manage it:**
- **Source of truth and data retention:**
- **Could Discord handle it natively?**
- **External services, intents, or permissions:**
- **Failure and recovery plan:**
- **Test and validation plan:**
- **Open questions:**
- **Status:** Idea / Exploring / Selected / Implemented / Parked / Dropped
