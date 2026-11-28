"""
FootyAnalytics Indonesia — Post-Match Tactical Diagnostic, Recommendation Engine,
Travel Distance Compensation, and Opposition Late-Goal Vulnerability Matrix.
"""

from __future__ import annotations

import json
import math
from typing import Any

from database import DEFAULT_DB_PATH, get_connection


def haversine_km(
    lat1: float | None,
    lon1: float | None,
    lat2: float | None,
    lon2: float | None,
) -> float:
    """Great-circle distance in kilometers between two Indonesian stadiums."""
    if None in (lat1, lon1, lat2, lon2):
        return 0.0
    r = 6371.0
    p1, p2 = math.radians(float(lat1)), math.radians(float(lat2))
    dp = math.radians(float(lat2) - float(lat1))
    dl = math.radians(float(lon2) - float(lon1))
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return round(2.0 * r * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a))), 1)


def travel_compensation_gamma(distance_km: float) -> float:
    """
    Indonesian archipelago travel fatigue compensation added to home advantage:
      - < 300 km (Derby / Inter-city Java): +0.00
      - 300-800 km (Cross-Java / Bali): +0.02 to +0.04
      - > 800 km (Java <-> Kalimantan / Sulawesi / Maluku): up to +0.09
    """
    if distance_km <= 250.0:
        return 0.0
    return round(min(0.09, ((distance_km - 250.0) / 1500.0) * 0.075), 4)


def travel_tag_for_distance(distance_km: float) -> dict[str, str]:
    if distance_km >= 1000.0:
        return {"label": f"Long-Haul Flight {int(round(distance_km)):,} km", "tone": "crimson"}
    if distance_km >= 450.0:
        return {"label": f"Inter-Island / Regional {int(round(distance_km)):,} km", "tone": "ochre"}
    if distance_km >= 120.0:
        return {"label": f"Away Trip {int(round(distance_km)):,} km", "tone": "cobalt"}
    return {"label": f"Local Derby {int(round(distance_km)):,} km", "tone": "emerald"}


def evaluate_match_diagnostics(
    match_id: str,
    team_id: str,
    team_name: str,
    gf: int,
    ga: int,
    xg: float,
    xga: float,
    shots_conceded: int,
    ppda: float,
    field_tilt: float,
    late_goal_conceded_pct: float,
    video_anomaly: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """
    Evaluate post-match statistical divergences and generate automated Indonesian
    coaching recommendation cards.
    """
    cards: list[dict[str, Any]] = []

    # 1. Finishing Anomaly: (xG - GF) >= 1.0
    xg_deficit = round(xg - gf, 2)
    if xg_deficit >= 1.0:
        sev = "CRITICAL" if xg_deficit >= 1.75 else "WARNING"
        cards.append(
            {
                "match_id": match_id,
                "team_id": team_id,
                "category": "FINISHING_EFFICIENCY",
                "severity": sev,
                "title": "Penyelesaian Peluang Tidak Efisien",
                "insight_text": (
                    f"{team_name} menciptakan {xg:.2f} xG namun hanya mencetak {gf} gol "
                    f"(defisit {xg_deficit:.2f} xG). Kualitas penciptaan peluang sudah dominan."
                ),
                "actionable_recommendation": (
                    "Struktur serangan bekerja baik. Tingkatkan latihan situasi 1v1 dan "
                    "pengambilan keputusan di kotak penalti. Jangan ubah sistem penciptaan peluang."
                ),
            }
        )

    # 2. Defensive Line Vulnerability: (GA - xGA) >= 1.0 and shots_conceded <= 5
    ga_excess = round(ga - xga, 2)
    if ga_excess >= 1.0 and shots_conceded <= 5:
        cards.append(
            {
                "match_id": match_id,
                "team_id": team_id,
                "category": "DEFENSIVE_LINE_DROP",
                "severity": "CRITICAL",
                "title": "Garis Pertahanan Terlalu Tinggi / Rentan Counter",
                "insight_text": (
                    f"{team_name} kebobolan {ga} gol dari hanya {shots_conceded} tembakan lawan "
                    f"(xGA {xga:.2f}, selisih +{ga_excess:.2f} gol di atas ekspektasi)."
                ),
                "actionable_recommendation": (
                    "Lawan mencetak gol efisien dari tembakan minim. Turunkan blok pertahanan "
                    "(drop deep 5-10 meter) dan perkuat rest-defence."
                ),
            }
        )

    # 3. Pressing Breakdown (PPDA > 16.0 and Field Tilt < 40%)
    if ppda > 16.0 and field_tilt < 40.0:
        sev = "CRITICAL" if ppda >= 18.0 else "WARNING"
        cards.append(
            {
                "match_id": match_id,
                "team_id": team_id,
                "category": "PRESSING_FATIGUE",
                "severity": sev,
                "title": "Garis Pressing Bocor & Kehilangan Teritori",
                "insight_text": (
                    f"{team_name} mencatat PPDA {ppda:.1f} (> 16.0) dengan Field Tilt hanya "
                    f"{field_tilt:.1f}% (< 40%), menandakan tekanan garis depan gagal memutus build-up lawan."
                ),
                "actionable_recommendation": (
                    "Lini depan kelelahan melakukan pressing. Lakukan rotasi penyerang sayap "
                    "dengan pemain bertipe high-workrate."
                ),
            }
        )

    # 4. TSG 75-90 Min Alert: historically concedes > 30% of goals after min 75
    if late_goal_conceded_pct > 30.0:
        sev = "CRITICAL" if late_goal_conceded_pct >= 38.0 else "WARNING"
        cards.append(
            {
                "match_id": match_id,
                "team_id": team_id,
                "category": "LATE_GOAL_VULNERABILITY",
                "severity": sev,
                "title": "Kerentanan Menit Akhir",
                "insight_text": (
                    f"Data TSG PT LIB menunjukkan {team_name} kebobolan {late_goal_conceded_pct:.1f}% "
                    f"total gol pada interval menit 75–90 (> ambang batas 30%)."
                ),
                "actionable_recommendation": (
                    "Pertimbangkan pergantian gelandang jangkar pada menit 65-70 untuk "
                    "menyegarkan perlindungan lini belakang."
                ),
            }
        )

    # 5. Stochastic Video Highlight Context Card
    if video_anomaly and video_anomaly.get("affected_team_id") == team_id:
        cards.append(
            {
                "match_id": match_id,
                "team_id": team_id,
                "category": "STOCHASTIC_NOISE",
                "severity": "INFO",
                "title": f"Konteks Video: {video_anomaly['anomaly_type'].replace('_', ' ')}",
                "insight_text": video_anomaly["tactical_explanation"],
                "actionable_recommendation": (
                    f"Model Dixon-Coles menurunkan bobot laga menjadi "
                    f"{int(float(video_anomaly.get('xg_adjustment_factor', 0.6)) * 100)}% "
                    f"agar evaluasi taktik tidak bereaksi berlebihan terhadap error individual."
                ),
            }
        )

    # 6. Positive baseline confirmation if no warnings fired
    if not cards:
        cards.append(
            {
                "match_id": match_id,
                "team_id": team_id,
                "category": "TACTICAL_EXECUTION",
                "severity": "INFO",
                "title": "Eksekusi Taktik Stabil & Sesuai Proyeksi",
                "insight_text": (
                    f"{team_name} menjaga keseimbangan xG ({xg:.2f} vs {gf} gol), "
                    f"PPDA ({ppda:.1f}), dan Field Tilt ({field_tilt:.1f}%) secara konsisten."
                ),
                "actionable_recommendation": (
                    "Pertahankan struktur pressing dan jarak antar-lini menjelang laga berikutnya; "
                    "fokuskan sesi taktik pada variasi bola mati."
                ),
            }
        )

    return cards


def get_opposition_scouting_matrix(
    team_id: str, db_name: str = DEFAULT_DB_PATH
) -> dict[str, Any]:
    """
    Build the Opposition Scouting & Late-Goal Vulnerability Matrix for a Liga 1 club:
      - Goals conceded breakdown by 15-minute intervals (0-15, 16-30, 31-45, 46-60, 61-75, 75-90)
      - Preferred formation, TSG benchmarks, danger zones
      - Recent matches & time-decayed form summary
    """
    conn = get_connection(db_name)
    try:
        team = conn.execute(
            "SELECT * FROM teams WHERE team_id = ?", (team_id,)
        ).fetchone()
        if not team:
            raise KeyError(f"Club not found: {team_id}")

        prior = conn.execute(
            "SELECT * FROM tsg_tactical_priors WHERE team_id = ? LIMIT 1", (team_id,)
        ).fetchone()
        bench = conn.execute(
            "SELECT * FROM tsg_tactical_benchmarks WHERE team_id = ?", (team_id,)
        ).fetchone()

        stats_row = conn.execute(
            """
            SELECT
                COUNT(*) AS matches_played,
                ROUND(AVG(s.xg), 2) AS avg_xg,
                ROUND(AVG(s.xga), 2) AS avg_xga,
                ROUND(AVG(s.ppda), 2) AS avg_ppda,
                ROUND(AVG(s.field_tilt), 1) AS avg_field_tilt,
                ROUND(AVG(s.possession_pct), 1) AS avg_possession,
                SUM(CASE WHEN s.is_home = 1 THEN m.home_score ELSE m.away_score END) AS total_gf,
                SUM(CASE WHEN s.is_home = 1 THEN m.away_score ELSE m.home_score END) AS total_ga
            FROM match_team_stats s
            JOIN matches m ON m.match_id = s.match_id
            WHERE s.team_id = ? AND m.status = 'FINISHED'
            """,
            (team_id,),
        ).fetchone()

        # Recent 6 matches for time-decayed H2H/form inspection
        recent_rows = conn.execute(
            """
            SELECT
                m.match_id, m.matchday, m.match_date, s.is_home,
                CASE WHEN s.is_home = 1 THEN at.team_id ELSE ht.team_id END AS opponent_id,
                CASE WHEN s.is_home = 1 THEN at.name ELSE ht.name END AS opponent_name,
                CASE WHEN s.is_home = 1 THEN at.short_name ELSE ht.short_name END AS opponent_short,
                CASE WHEN s.is_home = 1 THEN m.home_score ELSE m.away_score END AS gf,
                CASE WHEN s.is_home = 1 THEN m.away_score ELSE m.home_score END AS ga,
                s.xg, s.xga, s.ppda, s.field_tilt
            FROM match_team_stats s
            JOIN matches m ON m.match_id = s.match_id
            JOIN teams ht ON ht.team_id = m.home_team_id
            JOIN teams at ON at.team_id = m.away_team_id
            WHERE s.team_id = ? AND m.status = 'FINISHED'
            ORDER BY m.match_date DESC
            LIMIT 6
            """,
            (team_id,),
        ).fetchall()

        total_ga = int(stats_row["total_ga"] or 20) if stats_row else 20
        late_pct = float(
            bench["late_goal_conceded_pct"]
            if bench
            else (prior["late_goal_conceded_pct"] if prior else 30.0)
        )
        sp_pct = float(
            bench["set_piece_goal_pct"]
            if bench
            else (prior["goal_set_piece_pct"] if prior else 33.0)
        )
        avg_travel = float(bench["avg_travel_distance_km"] if bench else 650.0)

        if bench:
            intervals = [
                {"interval": "0-15'", "pct": round(float(bench["conceded_0_15_pct"]), 1)},
                {"interval": "16-30'", "pct": round(float(bench["conceded_16_30_pct"]), 1)},
                {"interval": "31-45'", "pct": round(float(bench["conceded_31_45_pct"]), 1)},
                {"interval": "46-60'", "pct": round(float(bench["conceded_46_60_pct"]), 1)},
                {"interval": "61-75'", "pct": round(float(bench["conceded_61_75_pct"]), 1)},
                {"interval": "75-90'", "pct": round(float(bench["conceded_75_90_pct"]), 1)},
            ]
            danger_zones = json.loads(bench["danger_zones"]) if bench["danger_zones"] else []
        else:
            rem = max(10.0, 100.0 - late_pct)
            intervals = [
                {"interval": "0-15'", "pct": round(rem * 0.16, 1)},
                {"interval": "16-30'", "pct": round(rem * 0.18, 1)},
                {"interval": "31-45'", "pct": round(rem * 0.22, 1)},
                {"interval": "46-60'", "pct": round(rem * 0.20, 1)},
                {"interval": "61-75'", "pct": round(rem * 0.24, 1)},
                {"interval": "75-90'", "pct": round(late_pct, 1)},
            ]
            danger_zones = []

        for iv in intervals:
            iv["est_goals"] = round((iv["pct"] / 100.0) * total_ga, 1)
            iv["risk_level"] = (
                "CRITICAL"
                if iv["pct"] >= 35.0
                else ("HIGH" if iv["pct"] >= 26.0 else ("MODERATE" if iv["pct"] >= 16.0 else "LOW"))
            )

        # Compute time-decayed weighted recent form (xi=0.0019 per day, ~7 days per matchday)
        weighted_pts = 0.0
        weighted_den = 0.0
        recent_form = []
        for idx, r in enumerate(recent_rows):
            w = math.exp(-0.0019 * (idx * 7.0))
            pts = 3 if r["gf"] > r["ga"] else (1 if r["gf"] == r["ga"] else 0)
            weighted_pts += w * pts
            weighted_den += w * 3.0
            recent_form.append(
                {
                    "match_id": r["match_id"],
                    "matchday": r["matchday"],
                    "venue": "H" if r["is_home"] else "A",
                    "opponent_id": r["opponent_id"],
                    "opponent_name": r["opponent_name"],
                    "opponent_short": r["opponent_short"],
                    "score": f"{r['gf']}-{r['ga']}",
                    "result": "W" if r["gf"] > r["ga"] else ("D" if r["gf"] == r["ga"] else "L"),
                    "xg": round(float(r["xg"]), 2),
                    "xga": round(float(r["xga"]), 2),
                    "decay_weight": round(w, 3),
                }
            )

        form_index = round((weighted_pts / weighted_den) * 100.0, 1) if weighted_den > 0 else 50.0

        return {
            "team": dict(team),
            "preferred_formation": prior["preferred_formation"] if prior else "4-3-3",
            "tsg_notes": prior["tsg_notes"] if prior else "",
            "benchmarks": {
                "late_goal_conceded_pct": round(late_pct, 1),
                "set_piece_goal_pct": round(sp_pct, 1),
                "avg_travel_distance_km": round(avg_travel, 1),
                "baseline_home_advantage": round(float(prior["baseline_home_advantage"]), 2) if prior else 0.40,
                "late_vulnerability_alert": late_pct > 30.0,
            },
            "season_metrics": dict(stats_row) if stats_row else {},
            "minute_intervals": intervals,
            "danger_zones": danger_zones,
            "time_decayed_form_index": form_index,
            "recent_matches": recent_form,
        }
    finally:
        conn.close()
