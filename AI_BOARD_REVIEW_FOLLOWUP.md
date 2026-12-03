# T2D Bot Advisory Board — Follow-up Review

**Date:** 2026-12-03  
**Purpose:** Reassess the Board's first recommendations using the implementation
details and technical caveats below. This is a request for analysis only; no
features have been selected for implementation.

## What we are asking

Please revisit your previous recommendations in light of this context. We want
to determine which ideas are genuinely useful for this bot and its members,
which are already covered, and which would add more ongoing maintenance than
value.

For each recommendation you retain or revise:

1. State the member need it addresses, and distinguish evidence from
   assumptions. Current user utilization and feedback are limited.
2. Identify whether it is already implemented, partially implemented, a
   genuine gap, or redundant with Discord's native features.
3. Give a realistic relative effort (small / medium / large) with the main
   reasons, technical dependencies, failure modes, and ongoing maintenance.
4. Describe the smallest useful implementation and how members would discover
   it.
5. Say what evidence or success measure would justify building it. Avoid
   assigning sprint dates without enough information.
6. Recommend one of: **do next**, **validate interest first**, **defer**, or
   **drop**.

Please correct any assumptions in your earlier answers that do not hold given
the current implementation. Keep the two perspectives distinct, then provide
a synthesis that calls out disagreements. In particular, distinguish a
technical possibility from a demonstrated member need.

## Project and implementation context

The accompanying `FEATURE_BLUEPRINT.md` is the project brief. The following
details are included here so this review can be evaluated on its own.

### Runtime and commands

- The bot is a Python application using `discord.py`, with `commands.Bot` and
  cogs loaded from `cogs/`.
- User-facing commands currently use the `!` prefix. There is a general `!help`,
  a birthday command group with `setme`, `removeme`, `list`, and `test`, and
  fantasy commands including `!fantasyhelp`, `!standings`, `!matchups`,
  `!waivers`, and `!seasonawards`.
- The bot requests Discord's privileged `message_content` and `members`
  intents. A slash-command migration could make it possible to remove
  `message_content` only after no prefix commands or other message-content
  features remain. The `members` intent is a separate decision and should not
  be assumed removable as part of that migration.
- Slash commands, hybrid commands, buttons, and modals are not currently
  implemented. A gradual command migration is possible, but it requires
  application-command registration/synchronization and testing the existing
  command behavior and permissions. Persistent views/buttons add lifecycle
  details such as stable component IDs and registering the view again after
  restart; they are not a prerequisite for useful slash commands.

### Birthdays and scheduled work

- Birthday entries are opt-in and stored as messages in the configured
  `#birthdays` channel; there is no separate database.
- Entries retain month/day, not birth year. Members can set/update and remove
  their entries; `!bday list` lists upcoming birthdays.
- The bot posts birthday celebrations at 8:30 AM America/New_York and a
  14-day heads-up. February 29 birthdays are observed on February 28 in
  non-leap years.
- `!bday test` previews real matching entries (if any) and a separate sample
  dry-run message. Birthday sends suppress user/role/everyone mentions.
- Birthday and Tuesday-recap work use `discord.ext.tasks.loop` checks that
  poll once a minute for a particular local hour/minute. The sent-today marker
  for birthday reminders is in memory. A restart at the wrong time can allow
  a duplicate; a delayed or missed check may also fail to run at the intended
  minute. Durable scheduling/deduplication would need explicit design.
- Scheduled-task exceptions are currently printed to process output. There
  is no dedicated administrator alerting or structured operational logging.

### Fantasy and configuration

- Fantasy data is obtained through `espn_api.football.League`. ESPN credentials
  (`ESPN_S2` and `SWID`) and the Discord token are read from environment
  variables, not stored in the repository's settings.
- The league year is currently configured as 2026. Recap-week calculation
  separately uses September 15, 2026 as its season anchor; season awards also
  label/output a season year. A season rollover therefore needs coordinated
  configuration and validation, not just changing one constant.
- Channel and role IDs are constants in shared Python configuration. The
  recap intentionally mentions a configured role. The bot's default
  `AllowedMentions` permits mentions broadly, so any new notification or
  role-picker behavior should explicitly constrain who can be pinged.
- The deployment host and process supervisor should be confirmed before
  recommending systemd-specific health checks or watchdog behavior.

## Important corrections and points to reassess

### Discoverability is a refinement, not a missing help system

There are already general and fantasy help commands, plus birthday command
instructions. A unified slash-command help flow could improve discovery, but
should be framed as improving an existing flow, not creating help from
nothing. Measure whether members struggle to find or use commands before
building a button menu.

Do not assume slash commands automatically eliminate all privileged intents:
they can eventually remove the need for `message_content` only if prefix
commands and other message-reading behavior are also removed. Review the
separate `members` intent independently.

### Birthday cleanup and time zones need a member-driven reason

The suggested nightly DM to members whose birthdays have not been updated in
two years has no reliable basis: the bot does not record a reconfirmation
date, and inactivity is not evidence that consent has been withdrawn. It
would add unsolicited DMs and more privacy/retention policy without solving
an established problem. Prefer an explicit, optional confirmation flow only
if members request it.

The existing birthday schedule is intentionally server-wide at 8:30 AM
Eastern. An optional per-user time zone changes the product behavior and
requires reliable timezone validation, DST handling, and a policy for when
to post in a shared channel. It is not a small display tweak.

Discord's native timestamp syntax can render a known event time in the
viewer's local time. That improves presentation, but it does not schedule
notifications at different local times for different members.

### Channel history as storage: trade-offs, not an automatic migration

The current birthday channel is the source of truth. At small scale, it may
be simpler than introducing a database. Manual edits/deletions can cause
inconsistency, and reading all channel history on every operation can become
slower as history grows. A cache or database could help, but then the design
must specify which store is authoritative, how edits/deletions are detected,
how to repair/rebuild data, and how to migrate and back up existing entries.
An admin sync command does not by itself resolve those questions.

Locking the channel against member edits may reduce accidental changes, but
could also make birthday data less transparent or harder for members to
manage. Validate the server's desired visibility and permissions before
recommending it.

### Fantasy features depend on data quality and identity mapping

Lineup warnings need the relevant roster/player status, bye-week and kickoff
information, and a defensible definition of statuses such as `OUT` or `IR`.
Before estimating effort, confirm what `espn_api` exposes, how current that
data is, and what happens when ESPN data is unavailable or stale. Alerts
should be opt-in or carefully rate-limited to avoid false positives and
unwanted pings.

A Monday matchup swing report similarly depends on live scores and knowing
which players remain active. It may be useful, but should not be assumed
trivial just because current matchup scores are available.

A proposed quick-look showing a member's own team record needs a mapping
between Discord users and ESPN fantasy teams. The current bot has no such
mapping. Avoid assuming that a Discord username reliably identifies an ESPN
team; adding a mapping would need a setup flow, ownership/permission rules,
and data-retention consideration.

### Prefer native Discord features where they meet the need

- Discord polls may already cover league votes; a custom poll system risks
  duplicating built-in behavior.
- Discord Scheduled Events may already show interested members. A bot RSVP
  tally should only be built if the native event view has a specific,
  demonstrated shortcoming.
- Private wishlist threads still require correct parent-channel permissions,
  explicit membership/invitations, and a clear owner-management flow. A
  thread is not automatically private to only the intended people merely
  because the bot creates it.
- If using an external trivia question set, verify its license; “open source”
  does not necessarily mean unrestricted reuse. Family-specific questions
  also require care around consent and personal information.

### Reliability, configuration, and observability

Admin-facing alerts are promising because scheduled failures currently go to
process output, but a Discord log channel should not receive every successful
job. That can create noise and obscure actionable failures. Consider
structured process logs first, then private alerts for important failure
transitions, with secret values and unnecessary personal data excluded.
ESPN authentication failures should be distinguished from transient network,
library, and offseason/API errors before telling an administrator to replace
credentials.

The current shared settings are Python constants; credentials are environment
variables. Centralizing non-secret settings may help season rollover, but
moving values to YAML and adding live reload are separate choices. A reload
path needs schema validation and a safe all-or-nothing update; otherwise a
bad edit could leave the running bot partially configured. A restart after a
reviewed change may be simpler. Never move credentials into a committed
configuration file.

A `/ping` latency reply demonstrates command responsiveness, not that ESPN
access or scheduled tasks are healthy. A process watchdog only helps if the
hosting environment and failure mode are known. Check deployment assumptions
before recommending systemd-specific work.

Command-name-only aggregate counts could inform prioritization, but still
constitute usage measurement. Decide whether to disclose collection, define
retention, and avoid storing user IDs or command arguments unless there is a
clear need. With a small user base, counts may be too sparse to support
strong conclusions.

## Requested output

Please return:

1. A concise correction of any claims in your first response that this context
   changes.
2. A table of retained/revised ideas with member need, current overlap,
   effort, main risks/dependencies, and recommendation (**do next**,
   **validate interest first**, **defer**, or **drop**).
3. Your top three recommendations, prioritized by expected member value and
   operational value, not by novelty.
4. Any questions that must be answered by the bot owner or server members
   before implementation.
5. A short list of ideas you would explicitly avoid implementing now, with
   reasons.

Please do not write code or treat this document as approval to implement
anything. The next step is to compare your renewed perspectives and decide
what, if anything, merits a member-interest check or a feature proposal.

## Owner update and request for the next Board response

**Update date:** 2026-12-03

The owner has now created an admin channel in Discord with the bot and the
owner. This gives us a practical destination to consider for operational
messages. The channel's ID, permissions, and the bot's ability to send to it
have not yet been verified in the application.

The owner agrees that the next planning focus should be how the bot should use
this admin channel: for actionable reminders, scheduled-task or integration
errors, operational logs, or some carefully scoped combination. We will settle
that operational design first, then reconvene before deciding whether to work
on QOL changes or new member-facing features. This is not approval to implement
anything yet.

### Corrections and distinctions for this review

- The current code does **not** have a `/ping` command. The existing user
  commands use the `!` prefix. Treat a ping/health command as a proposal, not
  existing functionality.
- Current league-wide commands do not need to map Discord members to ESPN
  teams. A mapping would only support future personalized features. Do not
  recommend building it as foundational work unless a specific feature is
  selected and members express interest.
- Prefix-command parsing is a reason to retain `message_content` while those
  commands remain. Birthday storage also reads channel history, but that
  REST history operation should be assessed separately; do not assume it
  independently requires the same Gateway intent without verifying the
  applicable Discord API behavior and permissions.
- A standalone `/help` proposal is distinct from migrating every existing
  command. Likewise, a health check is distinct from an alert: a successful
  ping does not establish that scheduled jobs or ESPN access are working.
- The bot's default allowed-mentions setting permits user, role, and everyone
  mentions. Admin alerts should not accidentally trigger pings; use an
  explicit no-mentions policy unless a specific, approved notification needs
  one.

### Focus for the next response: admin-channel operating plan

Please focus this response on a practical policy and minimal design for the
new admin channel, not on QOL or new member-facing features. Address:

1. **Message categories:** Which events merit an admin-channel message?
   Consider scheduled-task failures, repeated failures, ESPN authentication
   or availability problems, startup/shutdown, recovery after an incident,
   and admin action reminders. Distinguish actionable alerts from routine
   informational logs.
2. **Recommended initial scope:** Identify the smallest useful first stage.
   The scheduled tasks currently print exceptions to process output, so
   failure visibility is a known gap. Should the first stage alert only on
   actionable background-task failures, or include anything else?
3. **Noise and recovery:** Recommend severity, deduplication/cooldown, and
   whether to send a recovery notice. Avoid a message for every successful
   scheduled run unless there is a specific operational reason.
4. **Privacy and delivery safety:** Specify what must never be included
   (credentials, unnecessary personal data, untrusted message content), how
   to prevent accidental mentions, who should be able to view the channel,
   and what the fallback should be if Discord cannot receive the alert.
5. **Logs vs. alerts vs. health checks:** Explain which information belongs
   in process logs versus a Discord alert. If proposing a health check,
   distinguish a lightweight liveness check from an admin-only ESPN
   diagnostic; do not expose credentials or detailed exception text to
   ordinary members.
6. **Verification:** Give focused acceptance checks for the channel
   permissions, alert delivery, repeated-error suppression, safe message
   contents, and fallback logging. State any deployment/hosting facts that
   must be confirmed before choosing a logging destination.

Please give a concise recommendation and note any owner decisions still
needed. Do not write code, request secrets or channel credentials, or expand
this response into another feature roadmap. After we agree on the admin
channel's purpose and scope, we will discuss the next stage separately.
