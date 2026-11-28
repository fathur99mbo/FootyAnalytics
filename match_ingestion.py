"""
Automated Post-Match Ingestion, Live PT LIB Schedule Sync, & Tactical Recommendation Pipeline
for FootyAnalytics Indonesia (BRI Super League 2026/27).

Provides:
  1. `sync_tsg_benchmarks()` — populates `tsg_tactical_benchmarks` for all 18 BRI Super League
     clubs (15-min conceded intervals, set-piece %, avg Haversine travel distance, danger zones).
  2. `ingest_match_result(match_data)` — upserts match score & stats, triggers Hybrid Dixon-Coles
     recalculation (xi=0.0019), evaluates metrics via `tactical_engine.py`, and stores automated
     coaching cards in `analyst_recommendation_cards`.
  3. `sync_live_schedule_from_ptlib()` — fetches fresh completed results, LIVE matches, and
     upcoming schedule directly from PT LIB (`ligaindonesiabaru.com`), updates SQLite, generates
     new recommendation cards, and recalculates Dixon-Coles forecasts.
  4. `seed_liga1_diagnostic_showcase()` — ensures all 18 real clubs, benchmarks, real PT LIB
     matches, and coaching recommendation cards across all finished 2026/27 matches are populated.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from typing import Any

import pandas as pd

from database import DEFAULT_DB_PATH, get_connection, init_db
from dixon_coles import DixonColesModel
from ingest_indonesia import (
    ACTIVE_IDN_SEASON_ID,
    ACTIVE_IDN_SEASON_NAME,
    IDN_REFEREES,
    get_club_meta_map,
    ingest_indonesia_data,
    synthesize_match_stats_from_score,
)
from real_fixtures_fetcher import load_or_fetch_bri_super_league
from tactical_engine import evaluate_match_diagnostics, haversine_km

# Danger zones for all 18 real BRI Super League 2026/27 clubs
CLUB_DANGER_ZONES: dict[str, list[dict[str, str]]] = {
    "PERSIJA": [
        {"zone": "Central Build-Up Press Trap", "threat": "MODERATE", "note": "Skema 3 bek progresif sesekali menyisakan ruang di half-space saat wing-back naik tinggi."},
        {"zone": "Wide Transition Overload", "threat": "HIGH", "note": "Ancaman utama Macan Kemayoran datang dari overload sisi sayap menuju kotak penalti."},
    ],
    "PERSITA": [
        {"zone": "Direct Away Counter-Attack", "threat": "HIGH", "note": "Sangat mematikan saat transisi tandang (menang 3-2 di Segiri & 5-1 di Kediri)."},
        {"zone": "Back-Post Aerial Crosses", "threat": "MODERATE", "note": "Celah bertahan muncul saat fullback telat turun menutup umpan silang tiang jauh."},
    ],
    "DEWA": [
        {"zone": "High-Line Counter Vulnerability", "threat": "HIGH", "note": "Penguasaan bola tinggi (59%+) meninggalkan ruang lebar di belakang dua bek tengah."},
        {"zone": "Late-Game Compactness (75-90')", "threat": "MODERATE", "note": "29.8% kebobolan di kuartal akhir laga saat intensitas pressing menurun."},
    ],
    "BALI": [
        {"zone": "Back-Pass & Build-Up Pressure", "threat": "HIGH", "note": "Risiko blunder individual saat ditekan di area sepertiga pertahanan sendiri."},
        {"zone": "Aerial Set-Piece Threat (37%)", "threat": "HIGH", "note": "Lini serang tersubur liga (27 gol/10 laga) dengan kontribusi bola mati sangat tinggi."},
    ],
    "PERSIB": [
        {"zone": "Wide Free-Kick Delivery (Left Half-Space)", "threat": "HIGH", "note": "34.5% gol berasal dari situasi bola mati & crossing terarah ke tiang jauh."},
        {"zone": "Transition Behind Fullbacks (60-75')", "threat": "MODERATE", "note": "Celah singkat di belakang fullback saat high-press di GBLA."},
    ],
    "MADURA": [
        {"zone": "Final 15-Minute Concentration (75-90')", "threat": "HIGH", "note": "33.4% kebobolan di menit 75-90; perlu rotasi gelandang bertahan lebih awal."},
        {"zone": "Set-Piece Second Phase (36%)", "threat": "HIGH", "note": "Berbahaya dari eksekusi bola mati jarak menengah."},
    ],
    "JAVA": [
        {"zone": "Compact Mid-Block Counter", "threat": "HIGH", "note": "Organisasi 4-4-2 di Jatidiri memaksa lawan melepaskan tembakan jarak jauh."},
        {"zone": "Wide Channel Overloads", "threat": "MODERATE", "note": "Rentan ketika lawan memindahkan bola cepat dari sisi ke sisi."},
    ],
    "BHAYANGKARA": [
        {"zone": "Low-Block Defensive Discipline", "threat": "HIGH", "note": "Baru 1 kali kalah dalam 10 laga; rapat menutup zona 14 di Bandar Lampung."},
        {"zone": "Set-Piece Counter Threat (36.5%)", "threat": "MODERATE", "note": "Mengandalkan duel udara dan tendangan bebas langsung."},
    ],
    "PERSEBAYA": [
        {"zone": "Near-Post Corner & Set-Piece Scramble", "threat": "HIGH", "note": "Pertahanan solid (9 kebobolan/10 laga) dengan transisi sayap cepat di GBT."},
        {"zone": "High-Line Transition Channel", "threat": "MODERATE", "note": "Agresivitas flank kadang menyisakan ruang di belakang bek sayap."},
    ],
    "GARUDAYAKSA": [
        {"zone": "Late-Match Defensive Fatigue (75-90')", "threat": "HIGH", "note": "34.2% kebobolan di menit 75-90 saat tempo laga meningkat."},
        {"zone": "Direct Counter-Attack Trap", "threat": "HIGH", "note": "Kerap mencuri kemenangan tipis 1-0 lewat serangan balik cepat di Pakansari."},
    ],
    "AREMA": [
        {"zone": "Second-Phase Ball Recovery (75-90')", "threat": "CRITICAL", "note": "35.8% kebobolan di menit akhir akibat jarak antar-lini melebar pada laga terbuka."},
        {"zone": "Direct Vertical Counter Channel", "threat": "HIGH", "note": "Sangat produktif (20 gol/10 laga) namun juga kebobolan 20 gol."},
    ],
    "BORNEO": [
        {"zone": "Finishing Deficit & High-Line Counter", "threat": "HIGH", "note": "xG tinggi di Segiri belum terkonversi optimal; rentan transisi cepat seperti laga 2-3 vs Persita."},
        {"zone": "Away Travel Fatigue Advantage", "threat": "HIGH", "note": "Jarak terbang tinggi ke Samarinda memberi keunggulan fisik signifikan di kandang."},
    ],
    "PSM": [
        {"zone": "Direct Set-Piece & Long Throw (39%)", "threat": "CRITICAL", "note": "Rasio gol bola mati tertinggi di BRI Super League (39%)."},
        {"zone": "Low-Block Counter Trap", "threat": "HIGH", "note": "Sengaja melepas penguasaan bola untuk memancing lawan naik tinggi di Parepare."},
    ],
    "PERSIK": [
        {"zone": "Final 15-Minute Drop-Off (75-90')", "threat": "CRITICAL", "note": "36.4% kebobolan selepas menit 75; rawan gol beruntun saat tertinggal."},
        {"zone": "Transition Behind Fullbacks", "threat": "HIGH", "note": "Kebobolan 5 gol di kandang saat menghadapi transisi vertikal cepat Persita."},
    ],
    "ISENMULANG": [
        {"zone": "Final-Third Chance Creation Deficit", "threat": "CRITICAL", "note": "Baru mencetak 4 gol dari 10 laga; terlalu dalam bertahan sehingga minim dukungan serangan."},
        {"zone": "Late-Match Set-Piece Vulnerability (75-90')", "threat": "CRITICAL", "note": "38.2% kebobolan pada 15 menit terakhir akibat tekanan beruntun."},
    ],
    "PSIM": [
        {"zone": "Late-Match Defensive Collapse (75-90')", "threat": "CRITICAL", "note": "39.4% kebobolan terjadi setelah menit 75 — prioritas jaga jarak blok tengah."},
        {"zone": "Weak-Side Fullback Crossing", "threat": "HIGH", "note": "Sering terlambat menutup umpan silang tiang jauh di babak kedua."},
    ],
    "PSS": [
        {"zone": "Final Quarter Concentration (75-90')", "threat": "CRITICAL", "note": "41.2% kebobolan di menit 75-90 (kebobolan 20 gol dari 10 laga)."},
        {"zone": "Pressing Fatigue & Low Territory", "threat": "HIGH", "note": "PPDA melebar drastis di babak kedua saat menghadapi tim pressing tinggi."},
    ],
    "PERSIJAP": [
        {"zone": "Final 15-Minute Collapse (75-90')", "threat": "CRITICAL", "note": "43.6% kebobolan di menit 75-90 (tertinggi di BRI Super League 2026/27)."},
        {"zone": "Open-Space Counter Attacks", "threat": "CRITICAL", "note": "Belum meraih kemenangan (2 poin dari 10 laga); struktur rest-defence sangat rapuh."},
    ],
}


def sync_tsg_benchmarks(db_name: str = DEFAULT_DB_PATH) -> int:
    """Populate `tsg_tactical_benchmarks` from `teams` coordinates and `tsg_tactical_priors`."""
    init_db(db_name)
    conn = get_connection(db_name)
    try:
        rows = conn.execute(
            """
            SELECT t.team_id, t.stadium_latitude, t.stadium_longitude,
                   tp.late_goal_conceded_pct, tp.goal_set_piece_pct
            FROM teams t
            JOIN tsg_tactical_priors tp ON tp.team_id = t.team_id
            WHERE tp.season_name = ?
            """,
            (ACTIVE_IDN_SEASON_NAME,),
        ).fetchall()

        all_coords = [
            (r["team_id"], r["stadium_latitude"], r["stadium_longitude"]) for r in rows
        ]

        count = 0
        for r in rows:
            tid = r["team_id"]
            dists = [
                haversine_km(r["stadium_latitude"], r["stadium_longitude"], lat2, lon2)
                for other_id, lat2, lon2 in all_coords
                if other_id != tid
            ]
            avg_dist = round(sum(dists) / max(len(dists), 1), 1)
            late_pct = float(r["late_goal_conceded_pct"])
            sp_pct = float(r["goal_set_piece_pct"])

            rem = max(10.0, 100.0 - late_pct)
            c0_15 = round(rem * 0.15, 1)
            c16_30 = round(rem * 0.18, 1)
            c31_45 = round(rem * 0.22, 1)
            c46_60 = round(rem * 0.21, 1)
            c61_75 = round(max(1.0, 100.0 - late_pct - c0_15 - c16_30 - c31_45 - c46_60), 1)

            zones_json = json.dumps(CLUB_DANGER_ZONES.get(tid, []), ensure_ascii=False)
            conn.execute(
                """
                INSERT INTO tsg_tactical_benchmarks
                    (team_id, late_goal_conceded_pct, set_piece_goal_pct, avg_travel_distance_km,
                     conceded_0_15_pct, conceded_16_30_pct, conceded_31_45_pct,
                     conceded_46_60_pct, conceded_61_75_pct, conceded_75_90_pct, danger_zones)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(team_id) DO UPDATE SET
                    late_goal_conceded_pct = excluded.late_goal_conceded_pct,
                    set_piece_goal_pct = excluded.set_piece_goal_pct,
                    avg_travel_distance_km = excluded.avg_travel_distance_km,
                    conceded_0_15_pct = excluded.conceded_0_15_pct,
                    conceded_16_30_pct = excluded.conceded_16_30_pct,
                    conceded_31_45_pct = excluded.conceded_31_45_pct,
                    conceded_46_60_pct = excluded.conceded_46_60_pct,
                    conceded_61_75_pct = excluded.conceded_61_75_pct,
                    conceded_75_90_pct = excluded.conceded_75_90_pct,
                    danger_zones = excluded.danger_zones
                """,
                (tid, late_pct, sp_pct, avg_dist, c0_15, c16_30, c31_45, c46_60, c61_75, late_pct, zones_json),
            )
            count += 1

        conn.commit()
        return count
    finally:
        conn.close()


def _recalculate_liga1_dixon_coles(db_name: str = DEFAULT_DB_PATH) -> tuple[DixonColesModel, dict[str, Any]]:
    """Refit Hybrid Dixon-Coles (xi=0.0019) on all completed BRI Super League 2026/27 matches."""
    conn = get_connection(db_name)
    try:
        rows = conn.execute(
            """
            SELECT m.match_id, m.home_team_id AS home_team, m.away_team_id AS away_team,
                   m.home_score AS home_goals, m.away_score AS away_goals, m.match_date,
                   hs.xg AS home_xg, as_.xg AS away_xg
            FROM matches m
            LEFT JOIN match_team_stats hs ON hs.match_id = m.match_id AND hs.is_home = 1
            LEFT JOIN match_team_stats as_ ON as_.match_id = m.match_id AND as_.is_home = 0
            WHERE m.season_id = ?
              AND m.status = 'FINISHED'
              AND m.home_score IS NOT NULL AND m.away_score IS NOT NULL
            ORDER BY m.match_date ASC
            """,
            (ACTIVE_IDN_SEASON_ID,),
        ).fetchall()

        tsg_priors = {
            r["team_id"]: dict(r)
            for r in conn.execute(
                "SELECT * FROM tsg_tactical_priors WHERE season_name = ?",
                (ACTIVE_IDN_SEASON_NAME,),
            ).fetchall()
        }
        video_adj = {
            r["match_id"]: dict(r)
            for r in conn.execute(
                """
                SELECT v.* FROM match_video_adjustments v
                JOIN matches m ON m.match_id = v.match_id
                WHERE m.season_id = ?
                """,
                (ACTIVE_IDN_SEASON_ID,),
            ).fetchall()
        }

        ref_now = datetime.now(timezone.utc).replace(tzinfo=None)
        records = []
        for r in rows:
            dt = datetime.strptime(r["match_date"][:19], "%Y-%m-%d %H:%M:%S")
            days_ago = max(0.0, (ref_now - dt).total_seconds() / 86400.0)
            records.append(
                {
                    "match_id": r["match_id"],
                    "home_team": r["home_team"],
                    "away_team": r["away_team"],
                    "home_goals": int(r["home_goals"]),
                    "away_goals": int(r["away_goals"]),
                    "home_xg": float(r["home_xg"]) if r["home_xg"] is not None else 1.3,
                    "away_xg": float(r["away_xg"]) if r["away_xg"] is not None else 1.0,
                    "days_ago": days_ago,
                }
            )

        model = DixonColesModel(xi=0.0019)
        params = model.fit(pd.DataFrame(records), tsg_priors=tsg_priors, video_adjustments=video_adj)

        all_m = conn.execute(
            "SELECT match_id, home_team_id, away_team_id FROM matches WHERE season_id = ?",
            (ACTIVE_IDN_SEASON_ID,),
        ).fetchall()
        for m in all_m:
            pred = model.predict_match_probabilities(m["home_team_id"], m["away_team_id"])
            conn.execute(
                """
                INSERT INTO match_predictions
                    (match_id, home_attack_alpha, away_attack_alpha, home_defense_beta, away_defense_beta,
                     home_advantage_gamma, score_dependence_rho, prob_home_win, prob_draw, prob_away_win,
                     expected_home_goals, expected_away_goals)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(match_id) DO UPDATE SET
                    calculated_at = CURRENT_TIMESTAMP,
                    home_attack_alpha = excluded.home_attack_alpha,
                    away_attack_alpha = excluded.away_attack_alpha,
                    home_defense_beta = excluded.home_defense_beta,
                    away_defense_beta = excluded.away_defense_beta,
                    home_advantage_gamma = excluded.home_advantage_gamma,
                    score_dependence_rho = excluded.score_dependence_rho,
                    prob_home_win = excluded.prob_home_win,
                    prob_draw = excluded.prob_draw,
                    prob_away_win = excluded.prob_away_win,
                    expected_home_goals = excluded.expected_home_goals,
                    expected_away_goals = excluded.expected_away_goals
                """,
                (
                    m["match_id"],
                    pred["home_attack_alpha"], pred["away_attack_alpha"],
                    pred["home_defense_beta"], pred["away_defense_beta"],
                    pred["home_advantage_gamma"], pred["score_dependence_rho"],
                    pred["prob_home_win"], pred["prob_draw"], pred["prob_away_win"],
                    pred["expected_home_goals"], pred["expected_away_goals"],
                ),
            )
        conn.commit()
        return model, params
    finally:
        conn.close()


def _generate_and_store_cards_for_match(
    conn,
    match_id: str,
) -> list[dict[str, Any]]:
    """Evaluate both clubs in a finished match via tactical_engine and store cards in DB."""
    m = conn.execute(
        """
        SELECT m.match_id, m.home_team_id, m.away_team_id, m.home_score, m.away_score,
               ht.name AS home_name, at.name AS away_name
        FROM matches m
        JOIN teams ht ON ht.team_id = m.home_team_id
        JOIN teams at ON at.team_id = m.away_team_id
        WHERE m.match_id = ?
        """,
        (match_id,),
    ).fetchone()
    if not m or m["home_score"] is None or m["away_score"] is None:
        return []

    hs = conn.execute(
        "SELECT * FROM match_team_stats WHERE match_id = ? AND is_home = 1", (match_id,)
    ).fetchone()
    as_ = conn.execute(
        "SELECT * FROM match_team_stats WHERE match_id = ? AND is_home = 0", (match_id,)
    ).fetchone()
    if not hs or not as_:
        return []

    h_late_row = conn.execute(
        "SELECT late_goal_conceded_pct FROM tsg_tactical_priors WHERE team_id = ? LIMIT 1",
        (m["home_team_id"],),
    ).fetchone()
    a_late_row = conn.execute(
        "SELECT late_goal_conceded_pct FROM tsg_tactical_priors WHERE team_id = ? LIMIT 1",
        (m["away_team_id"],),
    ).fetchone()
    v_row = conn.execute(
        "SELECT * FROM match_video_adjustments WHERE match_id = ?", (match_id,)
    ).fetchone()
    v_dict = dict(v_row) if v_row else None

    home_cards = evaluate_match_diagnostics(
        match_id=match_id,
        team_id=m["home_team_id"],
        team_name=m["home_name"],
        gf=int(m["home_score"]),
        ga=int(m["away_score"]),
        xg=float(hs["xg"]),
        xga=float(hs["xga"]),
        shots_conceded=int(as_["shots_total"] or 8),
        ppda=float(hs["ppda"]),
        field_tilt=float(hs["field_tilt"]),
        late_goal_conceded_pct=float(h_late_row["late_goal_conceded_pct"]) if h_late_row else 25.0,
        video_anomaly=v_dict,
    )
    away_cards = evaluate_match_diagnostics(
        match_id=match_id,
        team_id=m["away_team_id"],
        team_name=m["away_name"],
        gf=int(m["away_score"]),
        ga=int(m["home_score"]),
        xg=float(as_["xg"]),
        xga=float(as_["xga"]),
        shots_conceded=int(hs["shots_total"] or 8),
        ppda=float(as_["ppda"]),
        field_tilt=float(as_["field_tilt"]),
        late_goal_conceded_pct=float(a_late_row["late_goal_conceded_pct"]) if a_late_row else 25.0,
        video_anomaly=v_dict,
    )

    all_cards = home_cards + away_cards
    conn.execute("DELETE FROM analyst_recommendation_cards WHERE match_id = ?", (match_id,))
    for c in all_cards:
        conn.execute(
            """
            INSERT INTO analyst_recommendation_cards
                (match_id, team_id, category, severity, title, insight_text, actionable_recommendation)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                c["match_id"], c["team_id"], c["category"], c["severity"],
                c["title"], c["insight_text"], c["actionable_recommendation"],
            ),
        )
    return all_cards


def ingest_match_result(
    match_data: dict[str, Any],
    db_name: str = DEFAULT_DB_PATH,
    recalculate_model: bool = True,
) -> dict[str, Any]:
    """
    Automated Post-Match Ingestion Pipeline:
      1. Inserts or updates match score & team stats in SQLite (`IDN_L1_2026_27`).
      2. Optionally records video highlight anomaly metadata.
      3. Evaluates match metrics via `tactical_engine.py` and persists coaching cards.
      4. Triggers Dixon-Coles recalculation (xi=0.0019) so team alpha/beta adapt immediately.
    """
    init_db(db_name)
    home_id = str(match_data["home_team_id"]).upper()
    away_id = str(match_data["away_team_id"]).upper()
    if home_id == away_id:
        raise ValueError("Home and away team IDs must be distinct.")

    matchday = int(match_data.get("matchday", 11))
    match_id = match_data.get("match_id") or f"IDN_SL26_W{matchday:02d}_{home_id}_{away_id}"
    match_date = match_data.get("match_date") or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    home_score = int(match_data["home_score"])
    away_score = int(match_data["away_score"])
    referee = match_data.get("referee", "Thoriq Alkatiri")

    home_xg = float(match_data.get("home_xg", max(0.4, home_score * 0.85)))
    away_xg = float(match_data.get("away_xg", max(0.3, away_score * 0.85)))
    home_shots = int(match_data.get("home_shots", max(home_score + 3, 12)))
    away_shots = int(match_data.get("away_shots", max(away_score + 2, 8)))
    home_sot = int(match_data.get("home_shots_on_target", max(home_score, round(home_shots * 0.38))))
    away_sot = int(match_data.get("away_shots_on_target", max(away_score, round(away_shots * 0.38))))
    home_ppda = float(match_data.get("home_ppda", 10.2))
    away_ppda = float(match_data.get("away_ppda", 11.4))
    home_tilt = float(match_data.get("home_field_tilt", 54.0))
    away_tilt = float(match_data.get("away_field_tilt", round(100.0 - home_tilt, 1)))
    home_poss = float(match_data.get("home_possession", 53.0))
    away_poss = float(match_data.get("away_possession", round(100.0 - home_poss, 1)))
    home_fouls = int(match_data.get("home_fouls", 12))
    away_fouls = int(match_data.get("away_fouls", 14))

    conn = get_connection(db_name)
    try:
        for tid in (home_id, away_id):
            if not conn.execute("SELECT 1 FROM teams WHERE team_id = ?", (tid,)).fetchone():
                raise KeyError(f"Unknown BRI Super League club: {tid}")

        conn.execute(
            """
            INSERT INTO matches
                (match_id, season_id, home_team_id, away_team_id, match_date, matchday,
                 home_score, away_score, status, referee)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'FINISHED', ?)
            ON CONFLICT(match_id) DO UPDATE SET
                match_date = excluded.match_date,
                matchday = excluded.matchday,
                home_score = excluded.home_score,
                away_score = excluded.away_score,
                status = 'FINISHED',
                referee = excluded.referee
            """,
            (match_id, ACTIVE_IDN_SEASON_ID, home_id, away_id, match_date, matchday, home_score, away_score, referee),
        )

        conn.execute("DELETE FROM match_team_stats WHERE match_id = ?", (match_id,))
        conn.execute(
            """
            INSERT INTO match_team_stats
                (match_id, team_id, is_home, possession_pct, shots_total, shots_on_target,
                 corners, fouls, xg, xga, ppda, field_tilt)
            VALUES (?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (match_id, home_id, home_poss, home_shots, home_sot, 6, home_fouls, home_xg, away_xg, home_ppda, home_tilt),
        )
        conn.execute(
            """
            INSERT INTO match_team_stats
                (match_id, team_id, is_home, possession_pct, shots_total, shots_on_target,
                 corners, fouls, xg, xga, ppda, field_tilt)
            VALUES (?, ?, 0, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (match_id, away_id, away_poss, away_shots, away_sot, 4, away_fouls, away_xg, home_xg, away_ppda, away_tilt),
        )

        if match_data.get("anomaly_type") and match_data.get("tactical_explanation"):
            vid_url = match_data.get(
                "video_highlight_url",
                f"https://www.youtube.com/results?search_query={home_id}+vs+{away_id}+BRI+Super+League+highlights",
            )
            conn.execute(
                """
                INSERT INTO match_video_adjustments
                    (match_id, video_highlight_url, anomaly_type, affected_team_id, tactical_explanation, xg_adjustment_factor)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(match_id) DO UPDATE SET
                    video_highlight_url = excluded.video_highlight_url,
                    anomaly_type = excluded.anomaly_type,
                    affected_team_id = excluded.affected_team_id,
                    tactical_explanation = excluded.tactical_explanation,
                    xg_adjustment_factor = excluded.xg_adjustment_factor
                """,
                (
                    match_id,
                    vid_url,
                    match_data["anomaly_type"],
                    match_data.get("affected_team_id", home_id),
                    match_data["tactical_explanation"],
                    float(match_data.get("xg_adjustment_factor", 0.55)),
                ),
            )

        cards = _generate_and_store_cards_for_match(conn, match_id)
        conn.commit()
    finally:
        conn.close()

    model_update = {}
    if recalculate_model:
        _, params = _recalculate_liga1_dixon_coles(db_name)
        model_update = {
            "converged": params["converged"],
            "gamma_home_adv": round(params["gamma"], 4),
            "rho_dependence": round(params["rho"], 4),
            "home_attack_alpha": round(params["alpha"][home_id], 4),
            "home_defense_beta": round(params["beta"][home_id], 4),
            "away_attack_alpha": round(params["alpha"][away_id], 4),
            "away_defense_beta": round(params["beta"][away_id], 4),
        }

    return {
        "status": "ingested",
        "match_id": match_id,
        "score": f"{home_score}-{away_score}",
        "xg": f"{home_xg:.2f}-{away_xg:.2f}",
        "cards_generated": len(cards),
        "recommendation_cards": cards,
        "dixon_coles_update": model_update,
    }


def sync_live_schedule_from_ptlib(
    db_name: str = DEFAULT_DB_PATH,
    force_refresh: bool = True,
) -> dict[str, Any]:
    """
    Pull fresh completed results, LIVE games, and upcoming fixtures from official PT LIB
    (`ligaindonesiabaru.com`), upsert them into SQLite, generate recommendation cards for
    newly completed matches, and recalculate Hybrid Dixon-Coles probabilities.
    """
    init_db(db_name)
    payload = load_or_fetch_bri_super_league(force_refresh=force_refresh)
    club_meta = get_club_meta_map()

    conn = get_connection(db_name)
    upserted = 0
    newly_finished = 0
    try:
        for idx, m in enumerate(payload["matches"]):
            h_id = m["home_team_id"]
            a_id = m["away_team_id"]
            if h_id not in club_meta or a_id not in club_meta:
                continue

            mid = m["match_id"]
            existing = conn.execute(
                "SELECT status, home_score, away_score FROM matches WHERE match_id = ?",
                (mid,),
            ).fetchone()

            conn.execute(
                """
                INSERT INTO matches
                    (match_id, season_id, home_team_id, away_team_id, match_date, matchday,
                     home_score, away_score, status, referee)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(match_id) DO UPDATE SET
                    match_date = excluded.match_date,
                    matchday = excluded.matchday,
                    home_score = COALESCE(excluded.home_score, matches.home_score),
                    away_score = COALESCE(excluded.away_score, matches.away_score),
                    status = CASE
                        WHEN matches.status = 'FINISHED' AND excluded.status != 'FINISHED' THEN matches.status
                        ELSE excluded.status
                    END
                """,
                (
                    mid, ACTIVE_IDN_SEASON_ID, h_id, a_id, m["match_date"], int(m["matchday"]),
                    m["home_score"], m["away_score"], m["status"], IDN_REFEREES[idx % len(IDN_REFEREES)],
                ),
            )
            upserted += 1

            # If match is finished and lacks stats, synthesize score-calibrated stats & cards
            if m["status"] == "FINISHED" and m["home_score"] is not None and m["away_score"] is not None:
                has_stats = conn.execute(
                    "SELECT COUNT(*) FROM match_team_stats WHERE match_id = ?", (mid,)
                ).fetchone()[0]
                if has_stats == 0 or (existing and existing["status"] != "FINISHED"):
                    st = synthesize_match_stats_from_score(
                        mid, club_meta[h_id], club_meta[a_id], int(m["home_score"]), int(m["away_score"])
                    )
                    conn.execute("DELETE FROM match_team_stats WHERE match_id = ?", (mid,))
                    conn.execute(
                        """
                        INSERT INTO match_team_stats
                            (match_id, team_id, is_home, possession_pct, shots_total, shots_on_target,
                             corners, fouls, xg, xga, ppda, field_tilt)
                        VALUES (?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (mid, h_id, st["h_poss"], st["h_shots"], st["h_sot"], st["h_corners"],
                         st["h_fouls"], st["h_xg"], st["a_xg"], st["h_ppda"], st["h_tilt"]),
                    )
                    conn.execute(
                        """
                        INSERT INTO match_team_stats
                            (match_id, team_id, is_home, possession_pct, shots_total, shots_on_target,
                             corners, fouls, xg, xga, ppda, field_tilt)
                        VALUES (?, ?, 0, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (mid, a_id, st["a_poss"], st["a_shots"], st["a_sot"], st["a_corners"],
                         st["a_fouls"], st["a_xg"], st["h_xg"], st["a_ppda"], st["a_tilt"]),
                    )
                    _generate_and_store_cards_for_match(conn, mid)
                    newly_finished += 1
        conn.commit()
    finally:
        conn.close()

    _, params = _recalculate_liga1_dixon_coles(db_name)
    return {
        "status": "synced",
        "source": payload["source"],
        "synced_at": payload["synced_at"],
        "synced_at_wib": payload["synced_at_wib"],
        "upserted_matches": upserted,
        "newly_finished_processed": newly_finished,
        "finished_count": payload["finished_count"],
        "live_count": payload["live_count"],
        "scheduled_count": payload["scheduled_count"],
        "dixon_coles_gamma": round(params["gamma"], 4),
        "dixon_coles_converged": params["converged"],
    }


def seed_liga1_diagnostic_showcase(db_name: str = DEFAULT_DB_PATH) -> dict[str, Any]:
    """
    Ensure all 18 real BRI Super League 2026/27 clubs, real PT LIB fixtures/results,
    TSG benchmarks, and automated recommendation cards across every finished match exist.
    """
    init_db(db_name)
    conn = get_connection(db_name)
    try:
        cnt = conn.execute(
            "SELECT COUNT(*) FROM matches WHERE season_id = ?",
            (ACTIVE_IDN_SEASON_ID,),
        ).fetchone()[0]
    finally:
        conn.close()

    if cnt == 0:
        ingest_indonesia_data(db_name)

    bench_cnt = sync_tsg_benchmarks(db_name)

    # Generate automated coaching recommendation cards for all real finished 2026/27 matches
    conn = get_connection(db_name)
    try:
        fin_ids = [
            r[0]
            for r in conn.execute(
                "SELECT match_id FROM matches WHERE season_id = ? AND status = 'FINISHED'",
                (ACTIVE_IDN_SEASON_ID,),
            ).fetchall()
        ]
        total_cards = 0
        for mid in fin_ids:
            cards = _generate_and_store_cards_for_match(conn, mid)
            total_cards += len(cards)
        conn.commit()
    finally:
        conn.close()

    _, params = _recalculate_liga1_dixon_coles(db_name)
    summary = {
        "status": "seeded_real_bri_super_league_2026_27",
        "tsg_benchmarks": bench_cnt,
        "finished_liga1_matches": len(fin_ids),
        "total_recommendation_cards": total_cards,
        "gamma_home_adv": round(params["gamma"], 4),
    }
    print(f"BRI Super League 2026/27 diagnostics complete: {summary}")
    return summary


if __name__ == "__main__":
    seed_liga1_diagnostic_showcase()
