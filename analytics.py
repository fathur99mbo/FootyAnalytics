"""
Tactical Diagnostic & Under-23 Scouting Analytical Engine for FootyAnalytics.
Computes:
  - Team PPDA, Field Tilt, xG vs Actual Goals, xGA vs Conceded
  - League-normalized tactical radar coordinates (0-100) and z-score anomalies
  - Under-23 Scouting Index comparing SPADL action contributions (xT, VAEP)
    against Transfermarkt market valuation
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

import numpy as np

from database import DEFAULT_DB_PATH, get_connection


def _compute_age(birth_date_str: str | None, reference: date | None = None) -> float:
    if not birth_date_str:
        return 21.0
    ref = reference or date(2026, 11, 27)
    bday = datetime.strptime(birth_date_str[:10], "%Y-%m-%d").date()
    return round((ref - bday).days / 365.25, 1)


def _min_max_scale(value: float, low: float, high: float, invert: bool = False) -> float:
    if abs(high - low) < 1e-9:
        return 50.0
    norm = (value - low) / (high - low)
    if invert:
        norm = 1.0 - norm
    return round(float(np.clip(norm * 100.0, 5.0, 100.0)), 1)


def get_team_tactical_diagnostics(
    team_id: str, db_name: str = DEFAULT_DB_PATH
) -> dict[str, Any]:
    """Return comprehensive tactical diagnostics, radar metrics, and anomalies for a team."""
    conn = get_connection(db_name)
    try:
        team_row = conn.execute(
            "SELECT * FROM teams WHERE team_id = ?", (team_id,)
        ).fetchone()
        if not team_row:
            raise KeyError(f"Team not found: {team_id}")

        # Aggregate season tactical stats for ALL teams to compute league baselines & percentiles
        agg_rows = conn.execute(
            """
            SELECT
                s.team_id,
                COUNT(*) AS matches_played,
                AVG(s.possession_pct) AS avg_possession,
                AVG(s.shots_total) AS avg_shots,
                AVG(s.shots_on_target) AS avg_sot,
                AVG(s.xg) AS avg_xg,
                AVG(s.xga) AS avg_xga,
                SUM(s.xg) AS total_xg,
                SUM(s.xga) AS total_xga,
                AVG(s.ppda) AS avg_ppda,
                AVG(s.field_tilt) AS avg_field_tilt,
                SUM(CASE WHEN s.is_home = 1 THEN m.home_score ELSE m.away_score END) AS total_goals,
                SUM(CASE WHEN s.is_home = 1 THEN m.away_score ELSE m.home_score END) AS total_conceded
            FROM match_team_stats s
            JOIN matches m ON m.match_id = s.match_id
            WHERE m.status = 'FINISHED'
            GROUP BY s.team_id
            """
        ).fetchall()

        all_stats = {r["team_id"]: dict(r) for r in agg_rows}
        if team_id not in all_stats:
            raise ValueError(f"No completed match statistics found for team {team_id}")

        t = all_stats[team_id]
        league_list = list(all_stats.values())

        def col_vals(key: str) -> np.ndarray:
            return np.array([float(x[key]) for x in league_list], dtype=float)

        league_avg = {
            "ppda": round(float(np.mean(col_vals("avg_ppda"))), 2),
            "field_tilt": round(float(np.mean(col_vals("avg_field_tilt"))), 1),
            "xg_per_match": round(float(np.mean(col_vals("avg_xg"))), 2),
            "xga_per_match": round(float(np.mean(col_vals("avg_xga"))), 2),
            "possession": round(float(np.mean(col_vals("avg_possession"))), 1),
            "shots_per_match": round(float(np.mean(col_vals("avg_shots"))), 1),
        }

        xg_diff_actual = float(t["total_goals"]) - float(t["total_xg"])
        xga_diff_actual = float(t["total_xga"]) - float(t["total_conceded"])  # positive = keeper/defense saving goals

        all_xg_over = np.array(
            [float(x["total_goals"]) - float(x["total_xg"]) for x in league_list]
        )

        # Normalized 0-100 radar metrics (higher = stronger tactical dimension)
        radar_axes = [
            {
                "axis": "Press Intensity",
                "code": "PPDA",
                "team_score": _min_max_scale(
                    t["avg_ppda"],
                    float(np.min(col_vals("avg_ppda"))),
                    float(np.max(col_vals("avg_ppda"))),
                    invert=True,  # Lower PPDA = more intense press
                ),
                "league_score": _min_max_scale(
                    league_avg["ppda"],
                    float(np.min(col_vals("avg_ppda"))),
                    float(np.max(col_vals("avg_ppda"))),
                    invert=True,
                ),
                "raw_value": round(float(t["avg_ppda"]), 2),
                "league_raw": league_avg["ppda"],
                "unit": "PPDA",
            },
            {
                "axis": "Field Tilt",
                "code": "TILT",
                "team_score": _min_max_scale(
                    t["avg_field_tilt"],
                    float(np.min(col_vals("avg_field_tilt"))),
                    float(np.max(col_vals("avg_field_tilt"))),
                ),
                "league_score": _min_max_scale(
                    league_avg["field_tilt"],
                    float(np.min(col_vals("avg_field_tilt"))),
                    float(np.max(col_vals("avg_field_tilt"))),
                ),
                "raw_value": round(float(t["avg_field_tilt"]), 1),
                "league_raw": league_avg["field_tilt"],
                "unit": "%",
            },
            {
                "axis": "Chance Creation",
                "code": "xG",
                "team_score": _min_max_scale(
                    t["avg_xg"],
                    float(np.min(col_vals("avg_xg"))),
                    float(np.max(col_vals("avg_xg"))),
                ),
                "league_score": _min_max_scale(
                    league_avg["xg_per_match"],
                    float(np.min(col_vals("avg_xg"))),
                    float(np.max(col_vals("avg_xg"))),
                ),
                "raw_value": round(float(t["avg_xg"]), 2),
                "league_raw": league_avg["xg_per_match"],
                "unit": "xG/90",
            },
            {
                "axis": "Defensive Solidity",
                "code": "xGA",
                "team_score": _min_max_scale(
                    t["avg_xga"],
                    float(np.min(col_vals("avg_xga"))),
                    float(np.max(col_vals("avg_xga"))),
                    invert=True,  # Lower xGA = stronger defense
                ),
                "league_score": _min_max_scale(
                    league_avg["xga_per_match"],
                    float(np.min(col_vals("avg_xga"))),
                    float(np.max(col_vals("avg_xga"))),
                    invert=True,
                ),
                "raw_value": round(float(t["avg_xga"]), 2),
                "league_raw": league_avg["xga_per_match"],
                "unit": "xGA/90",
            },
            {
                "axis": "Ball Control",
                "code": "POSS",
                "team_score": _min_max_scale(
                    t["avg_possession"],
                    float(np.min(col_vals("avg_possession"))),
                    float(np.max(col_vals("avg_possession"))),
                ),
                "league_score": _min_max_scale(
                    league_avg["possession"],
                    float(np.min(col_vals("avg_possession"))),
                    float(np.max(col_vals("avg_possession"))),
                ),
                "raw_value": round(float(t["avg_possession"]), 1),
                "league_raw": league_avg["possession"],
                "unit": "%",
            },
            {
                "axis": "Finishing Delta",
                "code": "G-xG",
                "team_score": _min_max_scale(
                    xg_diff_actual,
                    float(np.min(all_xg_over)),
                    float(np.max(all_xg_over)),
                ),
                "league_score": _min_max_scale(
                    0.0,
                    float(np.min(all_xg_over)),
                    float(np.max(all_xg_over)),
                ),
                "raw_value": round(xg_diff_actual, 2),
                "league_raw": 0.0,
                "unit": "G-xG",
            },
        ]

        # Z-score based tactical anomaly detection
        anomalies: list[dict[str, Any]] = []

        ppda_std = max(float(np.std(col_vals("avg_ppda"))), 0.5)
        ppda_z = (float(t["avg_ppda"]) - league_avg["ppda"]) / ppda_std
        if ppda_z <= -1.0:
            anomalies.append(
                {
                    "type": "HIGH_PRESS_OUTLIER",
                    "severity": "positive",
                    "metric": "PPDA",
                    "value": round(float(t["avg_ppda"]), 2),
                    "z_score": round(ppda_z, 2),
                    "title": "Elite Counter-Pressing Intensity",
                    "detail": f"Allows only {t['avg_ppda']:.1f} opponent passes per defensive action (league avg {league_avg['ppda']:.1f}).",
                }
            )
        elif ppda_z >= 1.0:
            anomalies.append(
                {
                    "type": "LOW_BLOCK_STRUCTURE",
                    "severity": "neutral",
                    "metric": "PPDA",
                    "value": round(float(t["avg_ppda"]), 2),
                    "z_score": round(ppda_z, 2),
                    "title": "Compact Mid/Low-Block Shape",
                    "detail": f"Concedes {t['avg_ppda']:.1f} PPDA by design, prioritizing compact transition traps over high pressing.",
                }
            )

        if xg_diff_actual >= 3.0:
            anomalies.append(
                {
                    "type": "XG_OVERPERFORMANCE",
                    "severity": "warning",
                    "metric": "Goals - xG",
                    "value": round(xg_diff_actual, 2),
                    "z_score": round(xg_diff_actual / max(float(np.std(all_xg_over)), 1.0), 2),
                    "title": "Clinical Finishing Overperformance (Regression Risk)",
                    "detail": f"Scored {int(t['total_goals'])} goals from {t['total_xg']:.1f} xG (+{xg_diff_actual:.1f}); monitor sustainability.",
                }
            )
        elif xg_diff_actual <= -2.5:
            anomalies.append(
                {
                    "type": "XG_UNDERPERFORMANCE",
                    "severity": "alert",
                    "metric": "Goals - xG",
                    "value": round(xg_diff_actual, 2),
                    "z_score": round(xg_diff_actual / max(float(np.std(all_xg_over)), 1.0), 2),
                    "title": "Finishing Underperformance (Positive Regression Candidate)",
                    "detail": f"Scored {int(t['total_goals'])} goals from {t['total_xg']:.1f} xG ({xg_diff_actual:.1f}); underlying chance quality exceeds output.",
                }
            )

        tilt_std = max(float(np.std(col_vals("avg_field_tilt"))), 1.0)
        tilt_z = (float(t["avg_field_tilt"]) - league_avg["field_tilt"]) / tilt_std
        if tilt_z >= 1.1:
            anomalies.append(
                {
                    "type": "TERRITORIAL_DOMINANCE",
                    "severity": "positive",
                    "metric": "Field Tilt",
                    "value": round(float(t["avg_field_tilt"]), 1),
                    "z_score": round(tilt_z, 2),
                    "title": "Sustained Final-Third Territorial Lock",
                    "detail": f"Commands {t['avg_field_tilt']:.1f}% of final-third passes vs {league_avg['field_tilt']:.1f}% league norm.",
                }
            )
        elif tilt_z <= -1.1:
            anomalies.append(
                {
                    "type": "DIRECT_TRANSITION_PROFILE",
                    "severity": "neutral",
                    "metric": "Field Tilt",
                    "value": round(float(t["avg_field_tilt"]), 1),
                    "z_score": round(tilt_z, 2),
                    "title": "Vertical Counter-Attacking Profile",
                    "detail": f"Only {t['avg_field_tilt']:.1f}% final-third share; relies on direct vertical entries rather than sustained siege.",
                }
            )

        if xga_diff_actual >= 2.5:
            anomalies.append(
                {
                    "type": "GOALKEEPING_OVERPERFORMANCE",
                    "severity": "positive",
                    "metric": "xGA - GA",
                    "value": round(xga_diff_actual, 2),
                    "z_score": round(xga_diff_actual / 2.5, 2),
                    "title": "Shot-Stopping Outperformance",
                    "detail": f"Conceded {int(t['total_conceded'])} goals from {t['total_xga']:.1f} xGA (+{xga_diff_actual:.1f} goals prevented).",
                }
            )

        if not anomalies:
            anomalies.append(
                {
                    "type": "BALANCED_PROFILE",
                    "severity": "positive",
                    "metric": "Composite",
                    "value": round(float(t["avg_xg"] - t["avg_xga"]), 2),
                    "z_score": 0.0,
                    "title": "Balanced Tactical Profile",
                    "detail": "Underlying PPDA, Field Tilt, and xG conversion track closely with sustainable league baselines.",
                }
            )

        # Recent 8 matches for xG vs Goals trend chart
        recent_rows = conn.execute(
            """
            SELECT
                m.match_id,
                m.matchday,
                m.match_date,
                s.is_home,
                CASE WHEN s.is_home = 1 THEN at.short_name ELSE ht.short_name END AS opponent,
                CASE WHEN s.is_home = 1 THEN m.home_score ELSE m.away_score END AS goals_for,
                CASE WHEN s.is_home = 1 THEN m.away_score ELSE m.home_score END AS goals_against,
                s.xg,
                s.xga,
                s.ppda,
                s.field_tilt,
                s.possession_pct
            FROM match_team_stats s
            JOIN matches m ON m.match_id = s.match_id
            JOIN teams ht ON ht.team_id = m.home_team_id
            JOIN teams at ON at.team_id = m.away_team_id
            WHERE s.team_id = ? AND m.status = 'FINISHED'
            ORDER BY m.match_date DESC
            LIMIT 8
            """,
            (team_id,),
        ).fetchall()

        recent_matches = [
            {
                "match_id": r["match_id"],
                "matchday": r["matchday"],
                "match_date": r["match_date"],
                "venue": "H" if r["is_home"] else "A",
                "opponent": r["opponent"],
                "goals_for": r["goals_for"],
                "goals_against": r["goals_against"],
                "xg": round(float(r["xg"]), 2),
                "xga": round(float(r["xga"]), 2),
                "ppda": round(float(r["ppda"]), 2),
                "field_tilt": round(float(r["field_tilt"]), 1),
                "possession_pct": round(float(r["possession_pct"]), 1),
            }
            for r in reversed(recent_rows)
        ]

        return {
            "team": dict(team_row),
            "matches_played": int(t["matches_played"]),
            "summary": {
                "ppda": round(float(t["avg_ppda"]), 2),
                "field_tilt": round(float(t["avg_field_tilt"]), 1),
                "possession_pct": round(float(t["avg_possession"]), 1),
                "shots_per_match": round(float(t["avg_shots"]), 1),
                "xg_per_match": round(float(t["avg_xg"]), 2),
                "xga_per_match": round(float(t["avg_xga"]), 2),
                "total_xg": round(float(t["total_xg"]), 2),
                "total_xga": round(float(t["total_xga"]), 2),
                "total_goals": int(t["total_goals"]),
                "total_conceded": int(t["total_conceded"]),
                "xg_delta": round(xg_diff_actual, 2),
                "xga_delta": round(xga_diff_actual, 2),
            },
            "league_averages": league_avg,
            "radar": radar_axes,
            "anomalies": anomalies,
            "recent_matches": recent_matches,
        }
    finally:
        conn.close()


def get_u23_scouting_report(
    position: str | None = None,
    max_age: float = 23.9,
    max_market_value_m: float | None = None,
    min_xt: float | None = None,
    team_id: str | None = None,
    search: str | None = None,
    sort_by: str = "scouting_index",
    db_name: str = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    """
    Compute Under-23 Scouting Index comparing SPADL action contributions
    (xT, VAEP offensive/defensive, progressive actions) against market value.
    """
    conn = get_connection(db_name)
    try:
        rows = conn.execute(
            """
            SELECT
                p.player_id,
                p.name,
                p.birth_date,
                p.nationality,
                p.primary_position,
                p.market_value_eur,
                p.reep_wikidata_id,
                p.current_team_id,
                t.name AS team_name,
                t.short_name AS team_short,
                em.transfermarkt_id,
                em.fbref_id,
                em.understat_id,
                em.api_football_id,
                COUNT(a.action_id) AS total_actions,
                COUNT(DISTINCT a.match_id) AS matches_logged,
                COALESCE(SUM(a.xt_value), 0.0) AS total_xt,
                COALESCE(SUM(a.vaep_offensive), 0.0) AS total_vaep_off,
                COALESCE(SUM(a.vaep_defensive), 0.0) AS total_vaep_def,
                COALESCE(SUM(CASE WHEN a.result = 'success' THEN 1 ELSE 0 END), 0) AS successful_actions,
                COALESCE(SUM(CASE WHEN a.action_type IN ('pass', 'dribble', 'cross', 'take_on')
                                   AND (a.end_x - a.start_x) >= 10.0 THEN 1 ELSE 0 END), 0) AS progressive_actions,
                COALESCE(SUM(CASE WHEN a.action_type = 'shot' THEN 1 ELSE 0 END), 0) AS shots,
                COALESCE(SUM(CASE WHEN a.action_type IN ('tackle', 'interception') THEN 1 ELSE 0 END), 0) AS defensive_actions
            FROM players p
            LEFT JOIN teams t ON t.team_id = p.current_team_id
            LEFT JOIN entity_id_mapping em
                ON em.entity_type = 'player' AND em.internal_id = p.player_id
            LEFT JOIN match_actions_spadl a ON a.player_id = p.player_id
            GROUP BY p.player_id
            """
        ).fetchall()

        results: list[dict[str, Any]] = []
        for r in rows:
            age = _compute_age(r["birth_date"])
            if age > max_age:
                continue

            pos = r["primary_position"] or "MF"
            if position and position.upper() != "ALL" and pos.upper() != position.upper():
                continue
            if team_id and r["current_team_id"] != team_id:
                continue

            mv_eur = float(r["market_value_eur"] or 10_000_000)
            mv_m = round(mv_eur / 1_000_000.0, 1)
            if max_market_value_m is not None and mv_m > max_market_value_m:
                continue

            if search:
                q = search.strip().lower()
                haystack = f"{r['name']} {r['team_name'] or ''} {r['nationality'] or ''} {pos}".lower()
                if q not in haystack:
                    continue

            matches_n = max(int(r["matches_logged"]), 1)
            total_actions = int(r["total_actions"])
            xt_per_90 = round(float(r["total_xt"]) / matches_n, 3)
            vaep_off_90 = round(float(r["total_vaep_off"]) / matches_n, 3)
            vaep_def_90 = round(float(r["total_vaep_def"]) / matches_n, 3)
            vaep_total_90 = round(vaep_off_90 + vaep_def_90, 3)
            success_rate = (
                round((int(r["successful_actions"]) / total_actions) * 100.0, 1)
                if total_actions > 0
                else 0.0
            )
            prog_per_90 = round(int(r["progressive_actions"]) / matches_n, 1)
            def_per_90 = round(int(r["defensive_actions"]) / matches_n, 1)

            if min_xt is not None and xt_per_90 < min_xt:
                continue

            # Raw performance impact combining xT progression + total VAEP
            raw_impact = (xt_per_90 * 1.8) + (vaep_off_90 * 1.25) + (vaep_def_90 * 1.15)
            # Age upside multiplier (younger players get modest ceiling bonus)
            age_bonus = max(0.0, (23.5 - age) * 2.2)
            # Market value efficiency: impact per log-scaled €M valuation
            val_efficiency = raw_impact / np.log1p(mv_m / 4.0)

            scouting_index = round(
                float(np.clip(36.0 + raw_impact * 38.0 + age_bonus, 40.0, 97.5)), 1
            )
            value_efficiency_score = round(
                float(np.clip(val_efficiency * 145.0, 35.0, 98.5)), 1
            )

            if value_efficiency_score >= 78.0 and mv_m <= 36.0:
                tag = "Undervalued Gem"
            elif scouting_index >= 82.0:
                tag = "Elite Prospect"
            elif value_efficiency_score >= 66.0:
                tag = "High Value"
            else:
                tag = "Monitor"

            results.append(
                {
                    "player_id": r["player_id"],
                    "name": r["name"],
                    "age": age,
                    "birth_date": r["birth_date"],
                    "nationality": r["nationality"],
                    "position": pos,
                    "team_id": r["current_team_id"],
                    "team_name": r["team_name"],
                    "team_short": r["team_short"],
                    "market_value_eur": mv_eur,
                    "market_value_m": mv_m,
                    "matches_logged": matches_n,
                    "total_actions": total_actions,
                    "xt_per_90": xt_per_90,
                    "vaep_off_per_90": vaep_off_90,
                    "vaep_def_per_90": vaep_def_90,
                    "vaep_total_per_90": vaep_total_90,
                    "progressive_per_90": prog_per_90,
                    "defensive_per_90": def_per_90,
                    "action_success_pct": success_rate,
                    "scouting_index": scouting_index,
                    "value_efficiency_score": value_efficiency_score,
                    "recruitment_tag": tag,
                    "external_ids": {
                        "reep_wikidata_id": r["reep_wikidata_id"],
                        "transfermarkt_id": r["transfermarkt_id"],
                        "fbref_id": r["fbref_id"],
                        "understat_id": r["understat_id"],
                        "api_football_id": r["api_football_id"],
                    },
                }
            )

        sort_map = {
            "scouting_index": lambda p: p["scouting_index"],
            "value_efficiency_score": lambda p: p["value_efficiency_score"],
            "xt_per_90": lambda p: p["xt_per_90"],
            "vaep_total_per_90": lambda p: p["vaep_total_per_90"],
            "market_value_m": lambda p: p["market_value_m"],
            "age": lambda p: p["age"],
        }
        key_fn = sort_map.get(sort_by, sort_map["scouting_index"])
        reverse = sort_by not in ("market_value_m", "age")
        results.sort(key=key_fn, reverse=reverse)
        return results
    finally:
        conn.close()


EUR_TO_IDR = 17_200.0
LIGA1_SEASON_MINUTES_REF = 13 * 90.0  # 13 completed matchdays (1,170 max mins)


def get_indonesia_u23_scouting(
    position: str | None = None,
    team_id: str | None = None,
    max_age: float = 24.0,
    search: str | None = None,
    sort_by: str = "undervalued_score",
    db_name: str = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    """
    Indonesian Liga 1 & Liga 2 U-23 Talent Scouting Engine.
    Filters birth_date >= '2003-01-01' and age <= max_age, ranking breakout candidates by:
        (Minutes Ratio * Performance) / Market Value
    """
    conn = get_connection(db_name)
    try:
        rows = conn.execute(
            """
            SELECT
                p.player_id,
                p.name,
                p.birth_date,
                p.nationality,
                p.primary_position,
                p.market_value_eur,
                p.reep_wikidata_id,
                p.contract_expiry,
                p.dominant_foot,
                p.youth_caps,
                p.is_u23_eligible,
                p.minutes_played,
                p.current_team_id,
                t.name AS team_name,
                t.short_name AS team_short,
                em.transfermarkt_id,
                em.fbref_id,
                em.api_football_id,
                COUNT(a.action_id) AS total_actions,
                COUNT(DISTINCT a.match_id) AS matches_logged,
                COALESCE(SUM(a.xt_value), 0.0) AS total_xt,
                COALESCE(SUM(a.vaep_offensive), 0.0) AS total_vaep_off,
                COALESCE(SUM(a.vaep_defensive), 0.0) AS total_vaep_def,
                COALESCE(SUM(CASE WHEN a.action_type = 'shot' AND a.result = 'success' THEN 1 ELSE 0 END), 0) AS shots_ok,
                COALESCE(SUM(CASE WHEN a.action_type IN ('pass', 'cross') AND a.result = 'success' AND a.xt_value >= 0.025 THEN 1 ELSE 0 END), 0) AS key_passes
            FROM players p
            JOIN teams t ON t.team_id = p.current_team_id
            LEFT JOIN entity_id_mapping em
                ON em.entity_type = 'player' AND em.internal_id = p.player_id
            LEFT JOIN match_actions_spadl a ON a.player_id = p.player_id
            WHERE p.player_id LIKE 'IDP%'
              AND p.birth_date >= '2003-01-01'
            GROUP BY p.player_id
            """
        ).fetchall()

        players: list[dict[str, Any]] = []
        for r in rows:
            age = _compute_age(r["birth_date"])
            if age > max_age:
                continue
            pos = r["primary_position"] or "MF"
            if position and position.upper() != "ALL" and pos.upper() != position.upper():
                continue
            if team_id and team_id.upper() != "ALL" and r["current_team_id"] != team_id.upper():
                continue
            if search:
                q = search.strip().lower()
                hay = f"{r['name']} {r['team_name']} {r['team_short']} {pos}".lower()
                if q not in hay:
                    continue

            mv_eur = float(r["market_value_eur"] or 150_000.0)
            mv_k = round(mv_eur / 1_000.0, 1)
            mv_idr_b = round((mv_eur * EUR_TO_IDR) / 1_000_000_000.0, 2)

            mins = int(r["minutes_played"] or 0)
            minutes_ratio = round(min(1.0, mins / LIGA1_SEASON_MINUTES_REF), 3)

            m_logged = max(int(r["matches_logged"]), 1)
            xt_90 = round(float(r["total_xt"]) / m_logged, 3)
            vaep_off_90 = round(float(r["total_vaep_off"]) / m_logged, 3)
            vaep_def_90 = round(float(r["total_vaep_def"]) / m_logged, 3)
            vaep_tot_90 = round(vaep_off_90 + vaep_def_90, 3)

            # Derive season goal contributions cleanly from SPADL shots & high-xT passes
            goals = max(0, int(round(int(r["shots_ok"] or 0) * (0.55 if pos in ("FW", "AM") else 0.30))))
            assists = max(0, int(round(int(r["key_passes"] or 0) * 0.22 + (1 if xt_90 >= 0.24 else 0))))
            goal_contributions = goals + assists

            raw_perf = (xt_90 * 2.1) + (vaep_off_90 * 1.35) + (vaep_def_90 * 1.25)
            perf_score = round(float(np.clip(42.0 + raw_perf * 40.0, 45.0, 96.0)), 1)

            mv_100k = max(mv_eur / 100_000.0, 0.5)
            raw_undervalued = (minutes_ratio * perf_score) / mv_100k
            undervalued_score = round(float(np.clip(raw_undervalued * 2.15, 35.0, 99.0)), 1)

            if undervalued_score >= 78.0:
                tag = "Breakout Gem"
            elif minutes_ratio >= 0.85 and perf_score >= 76.0:
                tag = "Key U-23 Starter"
            elif age <= 21.5:
                tag = "High Upside"
            else:
                tag = "Squad Core"

            players.append(
                {
                    "player_id": r["player_id"],
                    "name": r["name"],
                    "birth_date": r["birth_date"],
                    "age": age,
                    "nationality": r["nationality"],
                    "position": pos,
                    "team_id": r["current_team_id"],
                    "team_name": r["team_name"],
                    "team_short": r["team_short"],
                    "market_value_eur": mv_eur,
                    "market_value_k_eur": mv_k,
                    "market_value_idr_billion": mv_idr_b,
                    "market_value_label": f"€{int(mv_k)}K / Rp {mv_idr_b:.2f}M",
                    "contract_expiry": r["contract_expiry"],
                    "dominant_foot": r["dominant_foot"],
                    "youth_caps": int(r["youth_caps"] or 0),
                    "is_u23_eligible": bool(r["is_u23_eligible"]),
                    "minutes_played": mins,
                    "minutes_ratio": minutes_ratio,
                    "minutes_pct": round(minutes_ratio * 100.0, 1),
                    "goals": goals,
                    "assists": assists,
                    "goal_contributions": goal_contributions,
                    "xt_per_90": xt_90,
                    "vaep_off_per_90": vaep_off_90,
                    "vaep_def_per_90": vaep_def_90,
                    "vaep_total_per_90": vaep_tot_90,
                    "performance_score": perf_score,
                    "scouting_score": undervalued_score,
                    "undervalued_ratio": round(raw_undervalued, 2),
                    "undervalued_score": undervalued_score,
                    "recruitment_tag": tag,
                    "external_ids": {
                        "reep_wikidata_id": r["reep_wikidata_id"],
                        "transfermarkt_id": r["transfermarkt_id"],
                        "fbref_id": r["fbref_id"],
                        "api_football_id": r["api_football_id"],
                    },
                }
            )

        sort_map = {
            "undervalued_score": lambda x: x["undervalued_score"],
            "scouting_score": lambda x: x["scouting_score"],
            "performance_score": lambda x: x["performance_score"],
            "goal_contributions": lambda x: x["goal_contributions"],
            "minutes_played": lambda x: x["minutes_played"],
            "market_value_eur": lambda x: x["market_value_eur"],
            "age": lambda x: x["age"],
            "youth_caps": lambda x: x["youth_caps"],
        }
        key_fn = sort_map.get(sort_by, sort_map["undervalued_score"])
        reverse = sort_by not in ("market_value_eur", "age")
        players.sort(key=key_fn, reverse=reverse)
        return players
    finally:
        conn.close()


def get_indonesia_match_diagnostic(
    match_id: str, db_name: str = DEFAULT_DB_PATH
) -> dict[str, Any]:
    """
    Post-match diagnostic & video highlight explainer for a Liga 1 match.
    Combines match score/xG/PPDA/Field Tilt, Dixon-Coles projection, TSG PT LIB
    tactical priors, and qualitative video highlight anomaly context.
    """
    conn = get_connection(db_name)
    try:
        m = conn.execute(
            """
            SELECT m.*,
                   ht.name AS home_name, ht.short_name AS home_short, ht.stadium_name AS venue, ht.current_elo AS home_elo,
                   at.name AS away_name, at.short_name AS away_short, at.current_elo AS away_elo,
                   p.prob_home_win, p.prob_draw, p.prob_away_win,
                   p.expected_home_goals, p.expected_away_goals,
                   p.home_attack_alpha, p.away_attack_alpha, p.home_defense_beta, p.away_defense_beta,
                   p.home_advantage_gamma, p.score_dependence_rho
            FROM matches m
            JOIN teams ht ON ht.team_id = m.home_team_id
            JOIN teams at ON at.team_id = m.away_team_id
            LEFT JOIN match_predictions p ON p.match_id = m.match_id
            WHERE m.match_id = ?
            """,
            (match_id,),
        ).fetchone()
        if not m:
            raise KeyError(f"Match not found: {match_id}")

        hs = conn.execute(
            "SELECT * FROM match_team_stats WHERE match_id = ? AND is_home = 1", (match_id,)
        ).fetchone()
        as_ = conn.execute(
            "SELECT * FROM match_team_stats WHERE match_id = ? AND is_home = 0", (match_id,)
        ).fetchone()

        h_tsg = conn.execute(
            "SELECT * FROM tsg_tactical_priors WHERE team_id = ? ORDER BY prior_id DESC LIMIT 1",
            (m["home_team_id"],),
        ).fetchone()
        a_tsg = conn.execute(
            "SELECT * FROM tsg_tactical_priors WHERE team_id = ? ORDER BY prior_id DESC LIMIT 1",
            (m["away_team_id"],),
        ).fetchone()

        v_adj = conn.execute(
            "SELECT * FROM match_video_adjustments WHERE match_id = ?", (match_id,)
        ).fetchone()

        home_stats = dict(hs) if hs else None
        away_stats = dict(as_) if as_ else None
        home_tsg = dict(h_tsg) if h_tsg else None
        away_tsg = dict(a_tsg) if a_tsg else None

        if v_adj:
            video_block = {
                "has_anomaly": True,
                "anomaly_type": v_adj["anomaly_type"],
                "video_highlight_url": v_adj["video_highlight_url"],
                "affected_team_id": v_adj["affected_team_id"],
                "tactical_explanation": v_adj["tactical_explanation"],
                "xg_adjustment_factor": v_adj["xg_adjustment_factor"],
                "model_action": (
                    f"Likelihood weight scaled to {int(v_adj['xg_adjustment_factor'] * 100)}% "
                    f"and attack alpha shielded for {v_adj['affected_team_id']} to prevent blunder over-penalization."
                ),
            }
        else:
            q_slug = f"{m['home_name']}+vs+{m['away_name']}+BRI+Liga+1+highlights".replace(" ", "+")
            sp_note = ""
            if home_tsg and away_tsg:
                sp_note = (
                    f"TSG PT LIB tactical baseline: {m['home_name']} ({home_tsg['preferred_formation']}, "
                    f"{home_tsg['goal_set_piece_pct']}% set-piece goals, γ +{home_tsg['baseline_home_advantage']:.2f}) "
                    f"vs {m['away_name']} ({away_tsg['preferred_formation']}, "
                    f"{away_tsg['late_goal_conceded_pct']}% goals conceded in 75-90')."
                )
            video_block = {
                "has_anomaly": False,
                "anomaly_type": "BASELINE_TACTICAL_MATCH",
                "video_highlight_url": f"https://www.youtube.com/results?search_query={q_slug}",
                "affected_team_id": None,
                "tactical_explanation": sp_note or "Outcome aligned with underlying Dixon-Coles and xG expectations.",
                "xg_adjustment_factor": 1.0,
                "model_action": "Full match weight (100%) retained in Dixon-Coles parameter estimation.",
            }

        return {
            "match_id": m["match_id"],
            "season_id": m["season_id"],
            "matchday": m["matchday"],
            "match_date": m["match_date"],
            "status": m["status"],
            "venue": m["venue"],
            "referee": m["referee"],
            "home_team": {
                "team_id": m["home_team_id"],
                "name": m["home_name"],
                "short_name": m["home_short"],
                "elo": m["home_elo"],
                "score": m["home_score"],
                "stats": home_stats,
                "tsg_prior": home_tsg,
            },
            "away_team": {
                "team_id": m["away_team_id"],
                "name": m["away_name"],
                "short_name": m["away_short"],
                "elo": m["away_elo"],
                "score": m["away_score"],
                "stats": away_stats,
                "tsg_prior": away_tsg,
            },
            "dixon_coles": {
                "prob_home_win": m["prob_home_win"],
                "prob_draw": m["prob_draw"],
                "prob_away_win": m["prob_away_win"],
                "expected_home_goals": m["expected_home_goals"],
                "expected_away_goals": m["expected_away_goals"],
                "home_advantage_gamma": m["home_advantage_gamma"],
                "score_dependence_rho": m["score_dependence_rho"],
            },
            "video_diagnostic": video_block,
        }
    finally:
        conn.close()

