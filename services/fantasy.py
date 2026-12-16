"""Fantasy football recap and season-award calculations."""

import io
from types import SimpleNamespace

from core.config import LEAGUE_YEAR


def _is_placeholder_team(team) -> bool:
    if team is None:
        return False
    team_name = str(getattr(team, "team_name", "")).strip().lower()
    return team_name in {"bye", "byes"}


def _winner_team(match):
    home_team = getattr(match, "home_team", None)
    away_team = getattr(match, "away_team", None)
    home_score = getattr(match, "home_score", 0.0)
    away_score = getattr(match, "away_score", 0.0)

    if home_team is not None and (
        away_team is None or home_score > away_score
    ) and not _is_placeholder_team(home_team):
        return home_team, home_score
    if away_team is not None and (
        home_team is None or away_score > home_score
    ) and not _is_placeholder_team(away_team):
        return away_team, away_score
    return None, 0.0


def _league_champion(league):
    try:
        championship_matches = league.box_scores(14)
    except Exception:
        championship_matches = league.scoreboard(14)

    championship_candidates = []
    for match in championship_matches:
        if match is None:
            continue
        matchup_type = getattr(match, "matchup_type", "")
        if matchup_type in ("WINNERS_BRACKET", ""):
            winner, score = _winner_team(match)
            if winner is not None:
                championship_candidates.append((score, winner))

    if championship_candidates:
        _, champion = max(championship_candidates, key=lambda item: item[0])
        return getattr(champion, "team_name", "Our League Winner")

    return None


def generate_playoff_bracket_image(league, target_week=14):
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return None

    def get_matchups(week):
        try:
            matchups = league.box_scores(week)
        except Exception:
            try:
                matchups = league.scoreboard(week)
            except Exception:
                return []
        return [
            match for match in matchups
            if match is not None
            and getattr(match, "is_playoff", False)
        ]

    semis = [
        match for match in get_matchups(13)
        if getattr(match, "matchup_type", "") == "WINNERS_BRACKET"
    ]
    finale_matches = (
        [
            match for match in get_matchups(14)
            if getattr(match, "matchup_type", "") == "WINNERS_BRACKET"
        ]
        if target_week >= 14
        else []
    )
    if target_week == 13:
        semifinal_winners = [
            winner
            for semifinal in semis[:2]
            if (winner := _winner_team(semifinal)[0]) is not None
        ]
        if len(semifinal_winners) == 2:
            finale_matches = [
                SimpleNamespace(
                    home_team=semifinal_winners[0],
                    away_team=semifinal_winners[1],
                    home_score=0,
                    away_score=0,
                )
            ]
    consolation_matches = [
        match for match in get_matchups(target_week)
        if getattr(match, "matchup_type", "") in (
            "WINNERS_CONSOLATION_LADDER",
            "LOSERS_CONSOLATION_LADDER",
        )
    ]

    if not semis and not finale_matches:
        return None

    width, height = 1400, 820
    image = Image.new("RGB", (width, height), "#090f1f")
    draw = ImageDraw.Draw(image)
    try:
        title_font = ImageFont.truetype("arial.ttf", 42)
        round_font = ImageFont.truetype("arial.ttf", 26)
        card_font = ImageFont.truetype("arial.ttf", 21)
        score_font = ImageFont.truetype("arial.ttf", 24)
        small_font = ImageFont.truetype("arial.ttf", 17)
    except OSError:
        title_font = ImageFont.load_default()
        round_font = ImageFont.load_default()
        card_font = ImageFont.load_default()
        score_font = ImageFont.load_default()
        small_font = ImageFont.load_default()

    def matchup_card(match, x, y, card_width=430, card_height=138):
        home_team = getattr(match, "home_team", None)
        away_team = getattr(match, "away_team", None)
        home_name = getattr(home_team, "team_name", "BYE") if home_team else "BYE"
        away_name = getattr(away_team, "team_name", "BYE") if away_team else "BYE"
        home_score = float(getattr(match, "home_score", 0) or 0)
        away_score = float(getattr(match, "away_score", 0) or 0)
        completed = home_score != 0 or away_score != 0

        shadow = (0, 0, 0, 80)
        draw.rounded_rectangle(
            (x + 5, y + 7, x + card_width + 5, y + card_height + 7),
            radius=16,
            fill="#050816",
        )
        draw.rounded_rectangle(
            (x, y, x + card_width, y + card_height),
            radius=16,
            fill="#161d33",
            outline="#7c91d8",
            width=3,
        )
        draw.rectangle((x, y, x + 9, y + card_height), fill="#5269bd")

        winner = home_name if completed and home_score > away_score else away_name if completed else None
        for row, (name, score) in enumerate(((home_name, home_score), (away_name, away_score))):
            row_y = y + 24 + row * 56
            if name == winner:
                draw.rounded_rectangle(
                    (x + 18, row_y - 8, x + card_width - 18, row_y + 43),
                    radius=8,
                    fill="#26396f",
                )
            draw.text((x + 32, row_y), name, fill="#f8fafc", font=card_font)
            score_text = f"{score:.2f}" if completed or score else "—"
            draw.text(
                (x + card_width - 105, row_y),
                score_text,
                fill="#dbeafe",
                font=score_font,
            )

    def placeholder_card(title, x, y, card_width=430):
        draw.rounded_rectangle(
            (x, y, x + card_width, y + 138),
            radius=16,
            fill="#11182a",
            outline="#475569",
            width=3,
        )
        draw.text((x + 24, y + 24), title, fill="#94a3b8", font=card_font)
        draw.text((x + 24, y + 74), "Awaiting semifinal results", fill="#64748b", font=small_font)

    draw.text((48, 30), f"{LEAGUE_YEAR} PLAYOFF BRACKET", fill="#f8fafc", font=title_font)
    draw.text((51, 85), f"Week {target_week} final", fill="#93c5fd", font=round_font)

    draw.text((82, 140), "SEMIFINALS", fill="#93c5fd", font=round_font)
    draw.text((850, 140), "CHAMPIONSHIP", fill="#fbbf24", font=round_font)

    semi_positions = [(82, 190), (82, 410)]
    for index, match in enumerate(semis[:2]):
        matchup_card(match, *semi_positions[index])

    if finale_matches:
        final_match = finale_matches[0]
        matchup_card(final_match, 850, 270, card_width=470)
        champion = _winner_team(final_match)[0]
        if champion is not None:
            champion_name = getattr(champion, "team_name", "")
            draw.rounded_rectangle((850, 430, 1320, 500), radius=18, fill="#b45309", outline="#fbbf24", width=3)
            draw.text((875, 452), f"CHAMPION: {champion_name}", fill="#fff7ed", font=round_font)
    else:
        placeholder_card("Championship Game", 850, 270, card_width=470)

    draw.line((512, 259, 620, 259), fill="#5269bd", width=5)
    draw.line((512, 479, 620, 479), fill="#5269bd", width=5)
    draw.line((620, 259, 620, 479), fill="#5269bd", width=5)
    draw.line((620, 369, 850, 369), fill="#5269bd", width=5)

    if consolation_matches:
        draw.text((82, 610), "CONSOLATION BRACKET", fill="#94a3b8", font=round_font)
        for index, match in enumerate(consolation_matches[:4]):
            x = 82 + (index % 2) * 650
            y = 650 + (index // 2) * 78
            home_team = getattr(match, "home_team", None)
            away_team = getattr(match, "away_team", None)
            home_name = getattr(home_team, "team_name", "BYE") if home_team else "BYE"
            away_name = getattr(away_team, "team_name", "BYE") if away_team else "BYE"
            home_score = float(getattr(match, "home_score", 0) or 0)
            away_score = float(getattr(match, "away_score", 0) or 0)
            draw.rounded_rectangle((x, y, x + 600, y + 62), radius=12, fill="#11182a", outline="#334155", width=2)
            draw.text((x + 18, y + 18), f"{home_name}  {home_score:.2f}  —  {away_name}  {away_score:.2f}", fill="#e2e8f0", font=small_font)

    output = io.BytesIO()
    image.save(output, format="PNG")
    output.seek(0)
    return output


def generate_season_awards(league, max_week=14):
    last_completed_week = min(league.current_week - 1, max_week)
    if last_completed_week < 1:
        return "\nNot enough completed weeks to calculate seasonal awards yet!"

    high_score = -1.0
    high_score_info = "N/A"
    low_score = 9999.0
    low_score_info = "N/A"

    closest_margin = 9999.0
    closest_info = "N/A"
    biggest_margin = -1.0
    blowout_info = "N/A"

    team_scores = {}
    bench_points = {}
    injury_weeks = {}
    lineup_unavailable_weeks = []

    for week in range(1, last_completed_week + 1):
        try:
            box_scores = league.box_scores(week)
        except KeyError as error:
            if error.args != ("rosterForCurrentScoringPeriod",):
                raise
            box_scores = league.scoreboard(week)
            lineup_unavailable_weeks.append(week)

        for match in box_scores:
            if match is None:
                continue

            home_team = getattr(match, "home_team", None)
            away_team = getattr(match, "away_team", None)
            home_score = getattr(match, "home_score", 0.0)
            away_score = getattr(match, "away_score", 0.0)

            if _is_placeholder_team(home_team) or _is_placeholder_team(away_team):
                continue

            if (
                home_team
                and away_team
                and not (home_score == 0 and away_score == 0)
            ):
                home_name = getattr(home_team, "team_name", "Unknown")
                away_name = getattr(away_team, "team_name", "Unknown")
                home_totals = team_scores.setdefault(home_name, [0.0, 0.0])
                away_totals = team_scores.setdefault(away_name, [0.0, 0.0])
                home_totals[0] += home_score
                home_totals[1] += away_score
                away_totals[0] += away_score
                away_totals[1] += home_score

                for name, score in (
                    (home_name, home_score),
                    (away_name, away_score),
                ):
                    if score > high_score:
                        high_score = score
                        high_score_info = (
                            f"**{name}** ({score:.2f} pts in Week {week})"
                        )

                    if score < low_score:
                        low_score = score
                        low_score_info = (
                            f"**{name}** ({score:.2f} pts in Week {week})"
                        )

                margin = abs(home_score - away_score)
                winning_score = max(home_score, away_score)
                losing_score = min(home_score, away_score)

                if home_score == away_score:
                    matchup_text = (
                        f"**{home_name}** tied **{away_name}** "
                        f"({home_score:.2f} - {away_score:.2f}, "
                        f"in Week {week})"
                    )
                else:
                    winner = home_name if home_score > away_score else away_name
                    loser = away_name if home_score > away_score else home_name
                    matchup_text = (
                        f"**{winner}** over **{loser}** "
                        f"({winning_score:.2f} - {losing_score:.2f}, "
                        f"margin: {margin:.2f} in Week {week})"
                    )

                if margin < closest_margin:
                    closest_margin = margin
                    closest_info = matchup_text

                if margin > biggest_margin and margin > 0:
                    biggest_margin = margin
                    blowout_info = matchup_text

            lineups = (
                (home_team, getattr(match, "home_lineup", [])),
                (away_team, getattr(match, "away_lineup", [])),
            )

            for team_obj, lineup in lineups:
                if team_obj is None or not lineup:
                    continue

                team_name = getattr(team_obj, "team_name", "Unknown Team")
                bench_points.setdefault(team_name, 0.0)
                injury_weeks.setdefault(team_name, 0)

                for player in lineup:
                    slot = getattr(player, "slot_position", "")
                    points = getattr(player, "points", 0.0)
                    status = getattr(player, "injuryStatus", "ACTIVE")

                    if slot == "BE":
                        bench_points[team_name] += points

                    if status in ("OUT", "INJURY_RESERVE") or slot == "IR":
                        injury_weeks[team_name] += 1

    scoring_champ = (
        max(team_scores, key=lambda name: team_scores[name][0])
        if team_scores else None
    )
    punching_bag = (
        max(team_scores, key=lambda name: team_scores[name][1])
        if team_scores else None
    )

    unforeseen_team = (
        max(bench_points, key=bench_points.get) if bench_points else "N/A"
    )
    hospital_team = (
        max(injury_weeks, key=injury_weeks.get) if injury_weeks else "N/A"
    )

    awards_text = (
        f"\n🏅 **{LEAGUE_YEAR} SEASONAL AWARDS "
        f"(Through Week {last_completed_week})** 🏅\n"
    )
    if lineup_unavailable_weeks:
        unavailable_weeks = ", ".join(
            str(week) for week in lineup_unavailable_weeks
        )
        awards_text += (
            f"⚠️ ESPN did not provide historical lineups for Week(s) "
            f"{unavailable_weeks}; bench and injury totals exclude those weeks.\n"
        )

    awards_text += f"👑 **Highest Single-Week Score:** {high_score_info}\n"
    awards_text += f"💩 **Lowest Single-Week Score:** {low_score_info}\n"
    awards_text += f"🎯 **Closest Matchup:** {closest_info}\n"
    awards_text += f"💥 **Blowout of the Year:** {blowout_info}\n"

    if scoring_champ is not None:
        awards_text += (
            f"🔥 **Scoring Champ (Highest PF):** "
            f"{scoring_champ} ({team_scores[scoring_champ][0]:.2f} pts)\n"
        )
    else:
        awards_text += "🔥 **Scoring Champ (Highest PF):** N/A\n"

    if punching_bag is not None:
        awards_text += (
            f"🛡️ **Punching Bag (Highest PA):** "
            f"{punching_bag} ({team_scores[punching_bag][1]:.2f} pts)\n"
        )
    else:
        awards_text += "🛡️ **Punching Bag (Highest PA):** N/A\n"

    if bench_points:
        awards_text += (
            f"🔮 **Unforeseen (Points Left on Bench):** "
            f"{unforeseen_team} ({bench_points[unforeseen_team]:.2f} pts)\n"
        )
    else:
        awards_text += "🔮 **Unforeseen (Points Left on Bench):** N/A\n"

    if injury_weeks:
        awards_text += (
            f"🏥 **Hospital Ward (Injuries / Out / IR):** "
            f"{hospital_team} "
            f"({injury_weeks[hospital_team]} player-weeks)\n"
        )
    else:
        awards_text += "🏥 **Hospital Ward (Injuries / Out / IR):** N/A\n"

    return awards_text


def generate_recap_text(league, prefix_message="", target_week=None):
    if target_week is None:
        target_week = league.current_week - 1 if league.current_week > 1 else 1

    # Use scoreboard() for future weeks so ESPN doesn't fall back to the current week.
    if target_week > league.current_week:
        matchups = league.scoreboard(target_week)
    else:
        try:
            matchups = league.box_scores(target_week)
        except Exception:
            matchups = league.scoreboard(target_week)

    response = prefix_message

    if target_week == 14:
        response += (
            "🏆🎉 CHAMPIONSHIP FINALE & END OF SEASON RECAP 🎉🏆\n"
            f"The {LEAGUE_YEAR} Fantasy Football season has officially concluded! "
            "Here are the final championship results:\n\n"
        )
    elif target_week == 13:
        response += (
            "🔥🏈 PLAYOFF ROUND 1 & CONSOLATION RECAP: WEEK 13 🏈🔥\n"
            "Win or go home! Here is how the opening playoff round "
            "and consolation ladder shook out:\n\n"
        )
    else:
        response += (
            f"📊 🏆 THE TUESDAY RECAP: WEEK {target_week} FINAL SCORES "
            "🏆 📊\n"
            "The matchups are finalized! Here is how the league shook out:\n\n"
        )

    for match in matchups:
        if match is None:
            continue

        home_team = getattr(match, "home_team", None)
        away_team = getattr(match, "away_team", None)
        home_name = (
            getattr(home_team, "team_name", "Unknown Team")
            if home_team
            else "BYE"
        )
        home_score = getattr(match, "home_score", 0)
        away_name = (
            getattr(away_team, "team_name", "Unknown Team")
            if away_team
            else "BYE"
        )
        away_score = getattr(match, "away_score", 0)

        if home_score == 0 and away_score == 0:
            response += (
                f"🗓️ {home_name} vs. {away_name} "
                "(Upcoming / Unplayed)\n"
            )
        elif home_score > away_score:
            response += (
                f"✅ {home_name} ({home_score}) def. "
                f"{away_name} ({away_score})\n"
            )
        elif away_score > home_score:
            response += (
                f"✅ {away_name} ({away_score}) def. "
                f"{home_name} ({home_score})\n"
            )
        else:
            response += (
                f"🤝 {home_name} ({home_score}) TIED "
                f"{away_name} ({away_score})\n"
            )

    if target_week == 14:
        response += generate_season_awards(league, max_week=14)

        try:
            champion = _league_champion(league)
            if champion is not None:
                response += (
                    f"\n👑 ALL HAIL YOUR {LEAGUE_YEAR} LEAGUE CHAMPION: "
                    f"{champion.upper()}! 👑\n"
                )
        except Exception as e:
            print(f"Could not fetch final champion: {e}")

        response += (
            "\nThank you everyone for a great season! Automated weekly "
            "recaps are now paused until next year. Use `/fantasy standings` "
            "to view the final leaderboard."
        )
    elif target_week == 12:
        response += (
            "\n🚨 That wraps up the Regular Season! Playoff brackets and "
            "consolation ladders lock in for Week 13! Use `/fantasy standings` "
            "to see who made the cut."
        )
    elif target_week == 13:
        response += (
            "\n🏆 Next stop: THE CHAMPIONSHIP FINALE in Week 14! "
            "Use `/fantasy matchups` to see the title game!"
        )
    else:
        response += "\nUse `/fantasy standings` to see the updated league ranks!"

    return response
