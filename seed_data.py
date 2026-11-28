"""
Deterministic, realistic seed data generator for FootyAnalytics.
Initializes `football_analytics.db`, populates competitions, seasons, 12 Premier League
clubs, 132 finished matches + 6 upcoming/live matchday fixtures, tactical match stats,
Under-23 & senior players, SPADL match action logs, Reep/Transfermarkt entity ID mappings,
and fits the Dixon-Coles predictive model to persist match predictions.
"""

from __future__ import annotations

from datetime import datetime, timedelta
import math

import numpy as np
import pandas as pd

from database import DEFAULT_DB_PATH, get_connection, init_db
from dixon_coles import DixonColesModel


TEAMS_SEED = [
    # (team_id, name, short_name, stadium, lat, lon, elo, att, def_, ppda, tilt, poss, finish_bias)
    ("ARS", "Arsenal", "ARS", "Emirates Stadium", 51.5549, -0.1084, 1988.0, 1.92, 0.72, 8.1, 68.5, 61.2, 0.05),
    ("LIV", "Liverpool", "LIV", "Anfield", 53.4308, -2.9608, 1974.0, 1.98, 0.80, 7.6, 66.8, 59.8, 0.08),
    ("MCI", "Manchester City", "MCI", "Etihad Stadium", 53.4831, -2.2004, 1962.0, 1.88, 0.85, 8.8, 71.4, 65.5, -0.02),
    ("CHE", "Chelsea", "CHE", "Stamford Bridge", 51.4817, -0.1910, 1865.0, 1.68, 1.02, 9.4, 61.2, 57.6, -0.16),
    ("NEW", "Newcastle United", "NEW", "St James' Park", 54.9756, -1.6217, 1852.0, 1.62, 1.00, 9.6, 56.5, 52.8, 0.04),
    ("AVL", "Aston Villa", "AVL", "Villa Park", 52.5092, -1.8847, 1844.0, 1.56, 1.05, 10.8, 54.0, 53.4, 0.14),
    ("TOT", "Tottenham Hotspur", "TOT", "Tottenham Hotspur Stadium", 51.6043, -0.0664, 1815.0, 1.64, 1.24, 8.4, 60.5, 58.2, -0.06),
    ("BHA", "Brighton & Hove Albion", "BHA", "Amex Stadium", 50.8616, -0.0837, 1796.0, 1.48, 1.15, 9.8, 57.8, 56.9, -0.12),
    ("BOU", "AFC Bournemouth", "BOU", "Vitality Stadium", 50.7352, -1.8383, 1775.0, 1.46, 1.16, 8.9, 51.2, 48.5, -0.05),
    ("NFO", "Nottingham Forest", "NFO", "City Ground", 52.9400, -1.1328, 1768.0, 1.32, 0.98, 15.2, 37.4, 41.2, 0.24),
    ("BRE", "Brentford", "BRE", "Gtech Community Stadium", 51.4907, -0.2886, 1742.0, 1.44, 1.28, 12.1, 46.8, 46.5, 0.03),
    ("CRY", "Crystal Palace", "CRY", "Selhurst Park", 51.3983, -0.0855, 1730.0, 1.26, 1.18, 13.8, 42.5, 44.8, -0.15),
]

PLAYERS_SEED = [
    # (player_id, team_id, name, birth_date, nationality, pos, mv_eur, wikidata, tm_id, fbref_id, understat_id, api_id, xt_prof, vaep_off, vaep_def)
    ("P001", "ARS", "Ethan Nwaneri", "2007-03-21", "England", "AM", 45_000_000, "Q114021923", "890719", "7b5a1d9e", "11420", "382911", 0.34, 0.42, 0.11),
    ("P002", "ARS", "Myles Lewis-Skelly", "2006-09-26", "England", "DF", 32_000_000, "Q124618201", "890721", "9a2c4f11", "11421", "382914", 0.26, 0.24, 0.31),
    ("P003", "CHE", "Estevao Willian", "2007-04-24", "Brazil", "FW", 60_000_000, "Q115617228", "1056993", "e81f4d02", "12801", "410221", 0.41, 0.49, 0.08),
    ("P004", "CHE", "Romeo Lavia", "2004-01-06", "Belgium", "MF", 42_000_000, "Q108622382", "620412", "ecad9aa5", "10539", "284492", 0.22, 0.25, 0.34),
    ("P005", "BHA", "Carlos Baleba", "2004-01-03", "Cameroon", "MF", 38_000_000, "Q113470492", "973085", "a1390d2f", "10527", "351891", 0.28, 0.29, 0.39),
    ("P006", "BHA", "Yankuba Minteh", "2004-07-22", "Gambia", "FW", 30_000_000, "Q115578620", "1012534", "c3cf087d", "12744", "378122", 0.35, 0.38, 0.12),
    ("P007", "BHA", "Jack Hinshelwood", "2005-04-11", "England", "MF", 24_000_000, "Q118876245", "895127", "51218d9c", "11711", "349104", 0.23, 0.26, 0.28),
    ("P008", "BOU", "Dean Huijsen", "2005-04-14", "Spain", "DF", 28_000_000, "Q116189032", "890290", "87278bce", "11792", "342019", 0.25, 0.21, 0.41),
    ("P009", "BOU", "Milos Kerkez", "2003-11-07", "Hungary", "DF", 34_000_000, "Q109612485", "730861", "0ad53bcd", "11709", "291042", 0.31, 0.30, 0.27),
    ("P010", "CRY", "Adam Wharton", "2004-02-06", "England", "MF", 35_000_000, "Q113514776", "744149", "4b542852", "12408", "328441", 0.36, 0.33, 0.32),
    ("P011", "TOT", "Lucas Bergvall", "2006-02-02", "Sweden", "MF", 26_000_000, "Q114415683", "866246", "a04b2f6c", "12903", "371904", 0.29, 0.34, 0.22),
    ("P012", "TOT", "Archie Gray", "2006-03-12", "England", "DF", 30_000_000, "Q110218493", "896604", "f58515f5", "12904", "344201", 0.21, 0.22, 0.30),
    ("P013", "NEW", "Lewis Hall", "2004-09-08", "England", "DF", 32_000_000, "Q110482311", "670858", "da011f18", "10114", "284510", 0.32, 0.28, 0.29),
    ("P014", "NEW", "Lewis Miley", "2006-05-01", "England", "MF", 22_000_000, "Q118874931", "922769", "2c6835e5", "11386", "362912", 0.24, 0.27, 0.24),
    ("P015", "NFO", "Murillo", "2002-07-04", "Brazil", "DF", 48_000_000, "Q118120312", "1005649", "1704b0b8", "12123", "361442", 0.20, 0.19, 0.43),
    ("P016", "NFO", "Elliot Anderson", "2002-11-06", "England", "MF", 25_000_000, "Q104762519", "567576", "de31038e", "9154", "138908", 0.27, 0.31, 0.26),
    ("P017", "AVL", "Morgan Rogers", "2002-07-26", "England", "AM", 44_000_000, "Q61745689", "503743", "2e5915f1", "12412", "129718", 0.37, 0.44, 0.14),
    ("P018", "LIV", "Conor Bradley", "2003-07-09", "Northern Ireland", "DF", 28_000_000, "Q106957128", "624258", "bbd67769", "12113", "180317", 0.29, 0.27, 0.31),
    ("P019", "MCI", "Savinho", "2004-04-10", "Brazil", "FW", 55_000_000, "Q99519752", "743591", "fe6e7156", "11735", "266657", 0.43, 0.46, 0.09),
    ("P020", "MCI", "Rico Lewis", "2004-11-21", "England", "DF", 40_000_000, "Q113514780", "701057", "b57e066e", "10847", "284230", 0.28, 0.29, 0.25),
    ("P021", "BRE", "Yehor Yarmoliuk", "2004-03-01", "Ukraine", "MF", 14_000_000, "Q96623045", "669574", "907a5d7c", "11772", "278114", 0.25, 0.26, 0.30),
    ("P022", "BRE", "Kevin Schade", "2001-11-27", "Germany", "FW", 26_000_000, "Q107862451", "473050", "52afb588", "9156", "178077", 0.31, 0.36, 0.11),
    ("P023", "LIV", "Ryan Gravenberch", "2002-05-16", "Netherlands", "MF", 65_000_000, "Q56699237", "478573", "b8e740fb", "10697", "542", 0.30, 0.32, 0.37),
    ("P024", "ARS", "Bukayo Saka", "2001-09-05", "England", "FW", 140_000_000, "Q59306384", "433177", "bc7dc64d", "7322", "1460", 0.48, 0.54, 0.15),
]

REFEREES = [
    "Michael Oliver",
    "Anthony Taylor",
    "Chris Kavanagh",
    "Simon Hooper",
    "Stuart Attwell",
    "Craig Pawson",
    "Robert Jones",
    "Jarred Gillett",
]


def seed_database(db_name: str = DEFAULT_DB_PATH, force: bool = True) -> dict:
    """Initialize and populate `football_analytics.db` with realistic analytics data."""
    init_db(db_name)
    conn = get_connection(db_name)
    cur = conn.cursor()

    if not force:
        existing = cur.execute("SELECT COUNT(*) FROM matches").fetchone()[0]
        if existing > 0:
            conn.close()
            return {"status": "already_seeded", "matches": existing}

    # Clear tables in reverse FK order for idempotent re-seeding
    for tbl in [
        "match_predictions",
        "match_actions_spadl",
        "match_team_stats",
        "matches",
        "entity_id_mapping",
        "players",
        "teams",
        "seasons",
        "competitions",
    ]:
        cur.execute(f"DELETE FROM {tbl}")

    # 1. Competitions & Season
    cur.execute(
        "INSERT INTO competitions VALUES (?, ?, ?, ?)",
        ("EPL", "Premier League", "England", 1),
    )
    cur.execute(
        "INSERT INTO seasons VALUES (?, ?, ?, ?, ?)",
        ("EPL_2025_26", "EPL", "2025/26", "2025-08-15", "2026-05-24"),
    )

    # 2. Teams & Cross-Provider Mappings
    team_meta = {}
    for idx, row in enumerate(TEAMS_SEED, start=1):
        tid, name, short, stadium, lat, lon, elo, att, def_, ppda, tilt, poss, fbias = row
        cur.execute(
            """
            INSERT INTO teams (team_id, name, short_name, stadium_name, stadium_latitude, stadium_longitude, current_elo)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (tid, name, short, stadium, lat, lon, elo),
        )
        cur.execute(
            """
            INSERT INTO entity_id_mapping
                (entity_type, internal_id, reep_wikidata_id, transfermarkt_id, fbref_id, understat_id, api_football_id, clubelo_name)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "team",
                tid,
                f"Q{10000 + idx * 317}",
                str(10 + idx * 17),
                f"fb_{tid.lower()}",
                str(70 + idx),
                str(30 + idx),
                name,
            ),
        )
        team_meta[tid] = {
            "name": name,
            "att": att,
            "def": def_,
            "ppda": ppda,
            "tilt": tilt,
            "poss": poss,
            "finish_bias": fbias,
        }

    # 3. Players & Cross-Provider Mappings
    for p in PLAYERS_SEED:
        (
            pid, tid, name, bday, nat, pos, mv, wikidata, tm_id, fbref_id, understat_id, api_id, *_
        ) = p
        cur.execute(
            """
            INSERT INTO players
                (player_id, current_team_id, name, birth_date, nationality, primary_position, market_value_eur, reep_wikidata_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (pid, tid, name, bday, nat, pos, mv, wikidata),
        )
        cur.execute(
            """
            INSERT INTO entity_id_mapping
                (entity_type, internal_id, reep_wikidata_id, transfermarkt_id, fbref_id, understat_id, api_football_id, clubelo_name)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            ("player", pid, wikidata, tm_id, fbref_id, understat_id, api_id, None),
        )

    # 4. Generate 22 completed matchdays (12 teams -> 6 matches/matchday = 132 finished matches)
    # Using round-robin pairing (double round-robin: 22 matchdays)
    rng = np.random.default_rng(42)
    team_ids = [t[0] for t in TEAMS_SEED]
    n_teams = len(team_ids)

    def build_round_robin(ids: list[str]) -> list[list[tuple[str, str]]]:
        arr = list(ids)
        rounds = []
        for r in range(len(arr) - 1):
            pairs = []
            for i in range(len(arr) // 2):
                h, a = arr[i], arr[-(i + 1)]
                if r % 2 == 1 and i == 0:
                    h, a = a, h
                pairs.append((h, a))
            rounds.append(pairs)
            arr = [arr[0]] + [arr[-1]] + arr[1:-1]
        return rounds

    first_half = build_round_robin(team_ids)
    second_half = [[(a, h) for (h, a) in rnd] for rnd in first_half]
    all_rounds = first_half + second_half  # 22 rounds

    now_ref = datetime(2026, 11, 27, 19, 30)
    season_start = now_ref - timedelta(days=22 * 7 + 3)

    finished_match_ids_by_team: dict[str, list[str]] = {tid: [] for tid in team_ids}
    finished_rows_for_dc = []

    match_counter = 1
    for md_idx, pairs in enumerate(all_rounds, start=1):
        base_date = season_start + timedelta(days=(md_idx - 1) * 7)
        for p_idx, (home_id, away_id) in enumerate(pairs):
            match_id = f"EPL2526_MD{md_idx:02d}_{home_id}_{away_id}"
            m_date = base_date + timedelta(hours=p_idx * 2)
            hm = team_meta[home_id]
            am = team_meta[away_id]

            # Expected goals with home advantage (~1.18x)
            xg_h = float(np.clip(hm["att"] * am["def"] * 1.16 * rng.normal(1.0, 0.22), 0.25, 4.2))
            xg_a = float(np.clip(am["att"] * hm["def"] * 0.90 * rng.normal(1.0, 0.22), 0.20, 3.8))

            # Actual goals incorporate subtle team finishing bias for diagnostic realism
            lam_h = max(0.15, xg_h * (1.0 + hm["finish_bias"]))
            lam_a = max(0.15, xg_a * (1.0 + am["finish_bias"]))
            home_goals = int(min(rng.poisson(lam_h), 6))
            away_goals = int(min(rng.poisson(lam_a), 5))

            ref = REFEREES[(match_counter - 1) % len(REFEREES)]
            cur.execute(
                """
                INSERT INTO matches
                    (match_id, season_id, home_team_id, away_team_id, match_date, matchday, home_score, away_score, status, referee)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'FINISHED', ?)
                """,
                (
                    match_id,
                    "EPL_2025_26",
                    home_id,
                    away_id,
                    m_date.strftime("%Y-%m-%d %H:%M:%S"),
                    md_idx,
                    home_goals,
                    away_goals,
                    ref,
                ),
            )

            # Team tactical match stats
            raw_poss_h = 50.0 + (hm["poss"] - am["poss"]) * 0.65 + 2.2 + float(rng.normal(0, 3.2))
            poss_h = round(float(np.clip(raw_poss_h, 28.0, 74.0)), 1)
            poss_a = round(100.0 - poss_h, 1)

            raw_tilt_h = 50.0 + (hm["tilt"] - am["tilt"]) * 0.72 + 2.8 + float(rng.normal(0, 4.5))
            tilt_h = round(float(np.clip(raw_tilt_h, 22.0, 82.0)), 1)
            tilt_a = round(100.0 - tilt_h, 1)

            ppda_h = round(float(np.clip(hm["ppda"] + rng.normal(0, 1.3), 4.8, 22.0)), 2)
            ppda_a = round(float(np.clip(am["ppda"] + rng.normal(0, 1.3), 4.8, 22.0)), 2)

            shots_h = int(np.clip(round(xg_h * 7.8 + rng.normal(2.5, 2.2)), 4, 28))
            shots_a = int(np.clip(round(xg_a * 7.5 + rng.normal(2.0, 2.2)), 3, 24))
            sot_h = int(np.clip(round(shots_h * rng.uniform(0.28, 0.48)), home_goals, shots_h))
            sot_a = int(np.clip(round(shots_a * rng.uniform(0.26, 0.46)), away_goals, shots_a))

            cur.execute(
                """
                INSERT INTO match_team_stats
                    (match_id, team_id, is_home, possession_pct, shots_total, shots_on_target, corners, fouls, xg, xga, ppda, field_tilt)
                VALUES (?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    match_id,
                    home_id,
                    poss_h,
                    shots_h,
                    sot_h,
                    int(rng.integers(2, 11)),
                    int(rng.integers(6, 16)),
                    round(xg_h, 2),
                    round(xg_a, 2),
                    ppda_h,
                    tilt_h,
                ),
            )
            cur.execute(
                """
                INSERT INTO match_team_stats
                    (match_id, team_id, is_home, possession_pct, shots_total, shots_on_target, corners, fouls, xg, xga, ppda, field_tilt)
                VALUES (?, ?, 0, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    match_id,
                    away_id,
                    poss_a,
                    shots_a,
                    sot_a,
                    int(rng.integers(1, 10)),
                    int(rng.integers(7, 17)),
                    round(xg_a, 2),
                    round(xg_h, 2),
                    ppda_a,
                    tilt_a,
                ),
            )

            finished_match_ids_by_team[home_id].append(match_id)
            finished_match_ids_by_team[away_id].append(match_id)
            days_ago = max(0.0, (now_ref - m_date).total_seconds() / 86400.0)
            finished_rows_for_dc.append(
                {
                    "match_id": match_id,
                    "home_team": home_id,
                    "away_team": away_id,
                    "home_goals": home_goals,
                    "away_goals": away_goals,
                    "days_ago": days_ago,
                }
            )
            match_counter += 1

    # 5. Matchday 23: 1 LIVE marquee match + 5 upcoming SCHEDULED matches
    upcoming_fixtures = [
        ("EPL2526_MD23_ARS_LIV", "ARS", "LIV", now_ref - timedelta(minutes=34), "LIVE", 1, 1, "Michael Oliver"),
        ("EPL2526_MD23_MCI_CHE", "MCI", "CHE", now_ref + timedelta(hours=3), "SCHEDULED", None, None, "Anthony Taylor"),
        ("EPL2526_MD23_NEW_AVL", "NEW", "AVL", now_ref + timedelta(hours=20), "SCHEDULED", None, None, "Chris Kavanagh"),
        ("EPL2526_MD23_TOT_BHA", "TOT", "BHA", now_ref + timedelta(hours=22), "SCHEDULED", None, None, "Simon Hooper"),
        ("EPL2526_MD23_NFO_BOU", "NFO", "BOU", now_ref + timedelta(hours=24), "SCHEDULED", None, None, "Stuart Attwell"),
        ("EPL2526_MD23_BRE_CRY", "BRE", "CRY", now_ref + timedelta(hours=44), "SCHEDULED", None, None, "Robert Jones"),
    ]
    for mid, h_id, a_id, dt, status, hs, as_, ref in upcoming_fixtures:
        cur.execute(
            """
            INSERT INTO matches
                (match_id, season_id, home_team_id, away_team_id, match_date, matchday, home_score, away_score, status, referee)
            VALUES (?, 'EPL_2025_26', ?, ?, ?, 23, ?, ?, ?, ?)
            """,
            (mid, h_id, a_id, dt.strftime("%Y-%m-%d %H:%M:%S"), hs, as_, status, ref),
        )

    # 6. Populate SPADL action records for all players across their recent 6 matches
    action_types_by_pos = {
        "FW": ["pass", "dribble", "shot", "take_on", "cross"],
        "AM": ["pass", "dribble", "shot", "take_on", "cross", "interception"],
        "MF": ["pass", "dribble", "tackle", "interception", "take_on", "shot"],
        "DF": ["pass", "tackle", "interception", "dribble", "cross"],
    }
    action_idx = 1
    for p in PLAYERS_SEED:
        pid, tid, _name, _bday, _nat, pos, _mv, *_rest, xt_base, vaep_off_base, vaep_def_base = p
        team_matches = finished_match_ids_by_team[tid][-6:]
        types = action_types_by_pos.get(pos, ["pass", "tackle", "dribble"])

        for mid in team_matches:
            # 12 representative key SPADL events per player per match (~1,728 total rows)
            n_events = 12
            for ev in range(n_events):
                atype = types[int(rng.integers(0, len(types)))]
                period = 1 if ev < 6 else 2
                t_sec = round(float(rng.uniform(30, 2650)), 1)

                if pos in ("FW", "AM"):
                    sx = float(rng.uniform(52, 95))
                    ex = float(np.clip(sx + rng.normal(11, 8), 40, 104))
                elif pos == "MF":
                    sx = float(rng.uniform(32, 82))
                    ex = float(np.clip(sx + rng.normal(12, 9), 20, 102))
                else:
                    sx = float(rng.uniform(14, 65))
                    ex = float(np.clip(sx + rng.normal(13, 10), 10, 96))

                sy = float(rng.uniform(6, 62))
                ey = float(np.clip(sy + rng.normal(0, 12), 2, 66))

                success_prob = 0.78 if atype in ("pass", "dribble") else 0.64
                result = "success" if rng.random() < success_prob else "fail"

                # Scale event values so per-match sums align closely with player's true profile
                xt_val = round(
                    float(max(0.0, (xt_base / n_events) * rng.uniform(0.35, 1.85)))
                    if result == "success"
                    else 0.0,
                    4,
                )
                v_off = round(
                    float((vaep_off_base / n_events) * rng.uniform(0.4, 1.7))
                    if result == "success"
                    else -0.008,
                    4,
                )
                v_def = round(
                    float((vaep_def_base / n_events) * rng.uniform(0.4, 1.7))
                    if atype in ("tackle", "interception") or pos in ("DF", "MF")
                    else float((vaep_def_base / n_events) * rng.uniform(0.1, 0.9)),
                    4,
                )

                cur.execute(
                    """
                    INSERT INTO match_actions_spadl
                        (action_id, match_id, team_id, player_id, period_id, time_seconds,
                         start_x, start_y, end_x, end_y, action_type, result, xt_value, vaep_offensive, vaep_defensive)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        f"ACT_{action_idx:06d}",
                        mid,
                        tid,
                        pid,
                        period,
                        t_sec,
                        round(sx, 1),
                        round(sy, 1),
                        round(ex, 1),
                        round(ey, 1),
                        atype,
                        result,
                        xt_val,
                        v_off,
                        v_def,
                    ),
                )
                action_idx += 1

    # 7. Fit Dixon-Coles on completed matches and persist predictions for all matches
    dc_df = pd.DataFrame(finished_rows_for_dc)
    model = DixonColesModel(xi=0.0019)
    params = model.fit(dc_df)

    all_matches = cur.execute(
        "SELECT match_id, home_team_id, away_team_id FROM matches"
    ).fetchall()
    for m in all_matches:
        pred = model.predict_match_probabilities(m["home_team_id"], m["away_team_id"])
        cur.execute(
            """
            INSERT INTO match_predictions
                (match_id, home_attack_alpha, away_attack_alpha, home_defense_beta, away_defense_beta,
                 home_advantage_gamma, score_dependence_rho, prob_home_win, prob_draw, prob_away_win,
                 expected_home_goals, expected_away_goals)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                m["match_id"],
                pred["home_attack_alpha"],
                pred["away_attack_alpha"],
                pred["home_defense_beta"],
                pred["away_defense_beta"],
                pred["home_advantage_gamma"],
                pred["score_dependence_rho"],
                pred["prob_home_win"],
                pred["prob_draw"],
                pred["prob_away_win"],
                pred["expected_home_goals"],
                pred["expected_away_goals"],
            ),
        )

    conn.commit()
    conn.close()

    summary = {
        "status": "seeded",
        "teams": len(TEAMS_SEED),
        "players": len(PLAYERS_SEED),
        "finished_matches": len(finished_rows_for_dc),
        "upcoming_or_live_matches": len(upcoming_fixtures),
        "spadl_actions": action_idx - 1,
        "dixon_coles_converged": params["converged"],
        "gamma": round(params["gamma"], 4),
        "rho": round(params["rho"], 4),
    }
    print(f"Seed complete: {summary}")
    return summary


if __name__ == "__main__":
    seed_database(force=True)
