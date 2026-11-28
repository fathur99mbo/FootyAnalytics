"""
FootyAnalytics Indonesia (Liga 1 & Liga 2) + Global Analytics FastAPI Backend
- Indonesian Liga 1 & Liga 2 Endpoints:
    GET  /api/indonesia/matches
    GET  /api/indonesia/matches/{match_id}/diagnostic
    GET  /api/indonesia/scouting/u23
    GET  /api/indonesia/teams
    GET  /api/indonesia/teams/{team_id}/tactics
    POST /api/indonesia/simulate
- Core Platform Endpoints:
    GET  /api/health
    GET  /api/matches
    GET  /api/predictions/{match_id}
    POST /api/predictions/simulate
    GET  /api/teams
    GET  /api/teams/{team_id}/tactics
    GET  /api/scouting/u23
    GET  /api/connectors/status
    GET  /api/connectors/resolve/{identifier}
- Real-Time WebSocket:
    WS   /ws/live-match
- Standalone Dashboard SPA:
    GET  /
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
import random
from typing import Any

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
import pandas as pd
from pydantic import BaseModel

from analytics import (
    get_indonesia_match_diagnostic,
    get_indonesia_u23_scouting,
    get_team_tactical_diagnostics,
    get_u23_scouting_report,
)
from connectors import APIFootballConnector, EntityResolver, SoccerDataConnector
from dashboard_html import DASHBOARD_HTML
from database import DEFAULT_DB_PATH, get_connection, init_db
from dixon_coles import DixonColesModel
from ingest_indonesia import (
    ACTIVE_IDN_LEAGUE_NAME,
    ACTIVE_IDN_LIGA2_SEASON_ID,
    ACTIVE_IDN_SEASON_ID,
    ACTIVE_IDN_SEASON_NAME,
    LIGA1_API_FOOTBALL_ID,
    ingest_indonesia_data,
)
from match_ingestion import (
    ingest_match_result,
    seed_liga1_diagnostic_showcase,
    sync_live_schedule_from_ptlib,
    sync_tsg_benchmarks,
)
from featured_match_tracker import (
    clear_api_football_key,
    poll_featured_match,
    save_api_football_key,
    set_featured_match,
)
from real_fixtures_fetcher import load_or_fetch_bri_super_league
from seed_data import seed_database
from tactical_engine import (
    get_opposition_scouting_matrix,
    haversine_km,
    travel_compensation_gamma,
    travel_tag_for_distance,
)


class AppState:
    def __init__(self) -> None:
        self.dc_model = DixonColesModel(xi=0.0019)   # EPL baseline model
        self.idn_model = DixonColesModel(xi=0.0019)  # Liga 1 Hybrid TSG + Video model
        self.api_football = APIFootballConnector(ttl_seconds=60)
        self.soccerdata = SoccerDataConnector()
        self.entity_resolver = EntityResolver(DEFAULT_DB_PATH)
        self.fitted_at: str | None = None


state = AppState()


def _fit_season_model(
    season_id: str,
    use_tsg_and_video: bool = False,
) -> tuple[DixonColesModel, dict[str, Any]]:
    conn = get_connection(DEFAULT_DB_PATH)
    try:
        rows = conn.execute(
            """
            SELECT m.match_id,
                   m.home_team_id AS home_team,
                   m.away_team_id AS away_team,
                   m.home_score AS home_goals,
                   m.away_score AS away_goals,
                   m.match_date,
                   hs.xg AS home_xg,
                   as_.xg AS away_xg
            FROM matches m
            LEFT JOIN match_team_stats hs ON hs.match_id = m.match_id AND hs.is_home = 1
            LEFT JOIN match_team_stats as_ ON as_.match_id = m.match_id AND as_.is_home = 0
            WHERE m.season_id = ?
              AND m.status = 'FINISHED'
              AND m.home_score IS NOT NULL
              AND m.away_score IS NOT NULL
            ORDER BY m.match_date ASC
            """,
            (season_id,),
        ).fetchall()

        tsg_priors = None
        video_adj = None
        if use_tsg_and_video:
            tsg_rows = conn.execute(
                "SELECT * FROM tsg_tactical_priors WHERE season_name = ?",
                (ACTIVE_IDN_SEASON_NAME,),
            ).fetchall()
            tsg_priors = {r["team_id"]: dict(r) for r in tsg_rows}

            v_rows = conn.execute(
                """
                SELECT v.* FROM match_video_adjustments v
                JOIN matches m ON m.match_id = v.match_id
                WHERE m.season_id = ?
                """,
                (season_id,),
            ).fetchall()
            video_adj = {r["match_id"]: dict(r) for r in v_rows}
    finally:
        conn.close()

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
    params = model.fit(
        pd.DataFrame(records),
        tsg_priors=tsg_priors,
        video_adjustments=video_adj,
    )
    return model, params


def load_and_fit_model() -> dict[str, Any]:
    """Ensure both EPL and real BRI Super League 2026/27 data, benchmarks & cards exist, then fit models."""
    init_db(DEFAULT_DB_PATH)
    conn = get_connection(DEFAULT_DB_PATH)
    try:
        epl_cnt = conn.execute(
            "SELECT COUNT(*) FROM matches WHERE season_id = 'EPL_2025_26'"
        ).fetchone()[0]
        idn_cnt = conn.execute(
            "SELECT COUNT(*) FROM matches WHERE season_id = ?",
            (ACTIVE_IDN_SEASON_ID,),
        ).fetchone()[0]
        bench_cnt = conn.execute("SELECT COUNT(*) FROM tsg_tactical_benchmarks").fetchone()[0]
        cards_cnt = conn.execute("SELECT COUNT(*) FROM analyst_recommendation_cards").fetchone()[0]
    finally:
        conn.close()

    if epl_cnt == 0:
        seed_database(DEFAULT_DB_PATH, force=True)
    if idn_cnt == 0:
        ingest_indonesia_data(DEFAULT_DB_PATH)
        seed_liga1_diagnostic_showcase(DEFAULT_DB_PATH)
    elif bench_cnt < 18 or cards_cnt == 0:
        seed_liga1_diagnostic_showcase(DEFAULT_DB_PATH)

    state.dc_model, epl_params = _fit_season_model("EPL_2025_26", use_tsg_and_video=False)
    state.idn_model, idn_params = _fit_season_model(ACTIVE_IDN_SEASON_ID, use_tsg_and_video=True)
    state.fitted_at = datetime.now(timezone.utc).isoformat()
    return {"epl": epl_params, "indonesia": idn_params}


def _model_for_team(team_id: str) -> DixonColesModel:
    if team_id in state.idn_model.params.get("alpha", {}):
        return state.idn_model
    return state.dc_model


@asynccontextmanager
async def lifespan(_app: FastAPI):
    load_and_fit_model()
    yield


app = FastAPI(
    title="FootyAnalytics Indonesia API",
    description="Real-time football predictive analytics (Hybrid Dixon-Coles + TSG PT LIB Priors + Travel Distance Compensation + Video Anomaly Calibration), automated coaching cards, and Indonesian U-23 scouting hub.",
    version="2.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

STATIC_DIR = Path(__file__).resolve().parent / "static"
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.api_route("/manifest.webmanifest", methods=["GET", "HEAD"], include_in_schema=False)
async def serve_pwa_manifest() -> FileResponse:
    """Serve the Android/iOS Progressive Web App manifest."""
    manifest_path = STATIC_DIR / "manifest.webmanifest"
    if not manifest_path.exists():
        raise HTTPException(status_code=404, detail="PWA manifest not found.")
    return FileResponse(
        manifest_path,
        media_type="application/manifest+json",
        headers={"Cache-Control": "public, max-age=3600"},
    )


@app.api_route("/sw.js", methods=["GET", "HEAD"], include_in_schema=False)
async def serve_service_worker() -> FileResponse:
    """Serve the root-scoped Service Worker for Android PWA offline shell & installability."""
    sw_path = STATIC_DIR / "sw.js"
    if not sw_path.exists():
        raise HTTPException(status_code=404, detail="Service worker not found.")
    return FileResponse(
        sw_path,
        media_type="application/javascript",
        headers={"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"},
    )


class SimulateRequest(BaseModel):
    home_team_id: str
    away_team_id: str


class InPlayCalcRequest(BaseModel):
    home_team_id: str
    away_team_id: str
    home_goals: int = 0
    away_goals: int = 0
    minute: int = 0
    home_red_cards: int = 0
    away_red_cards: int = 0


class FeaturedMatchSelectRequest(BaseModel):
    match_id: str
    api_football_fixture_id: int | None = None
    auto_enabled: bool = True


class ApiKeyConfigRequest(BaseModel):
    api_key: str | None = None
    clear: bool = False


class MatchIngestRequest(BaseModel):
    match_id: str | None = None
    matchday: int = 14
    match_date: str | None = None
    home_team_id: str
    away_team_id: str
    home_score: int
    away_score: int
    home_xg: float | None = None
    away_xg: float | None = None
    home_shots: int | None = None
    away_shots: int | None = None
    home_shots_on_target: int | None = None
    away_shots_on_target: int | None = None
    home_ppda: float | None = None
    away_ppda: float | None = None
    home_field_tilt: float | None = None
    away_field_tilt: float | None = None
    home_possession: float | None = None
    away_possession: float | None = None
    home_fouls: int | None = None
    away_fouls: int | None = None
    referee: str | None = "Thoriq Alkatiri"
    video_highlight_url: str | None = None
    anomaly_type: str | None = None
    affected_team_id: str | None = None
    tactical_explanation: str | None = None
    xg_adjustment_factor: float | None = 0.55


@app.api_route("/api/health", methods=["GET", "HEAD"])
async def health_check() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "FootyAnalytics Indonesia",
        "model": {
            "engine": "Hybrid Dixon-Coles Bivariate Poisson",
            "xi_decay": state.dc_model.xi,
            "teams_fitted": len(state.dc_model.teams),
            "gamma_home_adv": round(state.dc_model.params.get("gamma", 0.0), 4),
            "rho_dependence": round(state.dc_model.params.get("rho", 0.0), 4),
            "converged": state.dc_model.params.get("converged", False),
            "fitted_at": state.fitted_at,
        },
        "indonesia_model": {
            "league": "BRI Liga 1 Indonesia (API-Football ID 279)",
            "xi_decay": state.idn_model.xi,
            "teams_fitted": len(state.idn_model.teams),
            "gamma_home_adv": round(state.idn_model.params.get("gamma", 0.0), 4),
            "rho_dependence": round(state.idn_model.params.get("rho", 0.0), 4),
            "converged": state.idn_model.params.get("converged", False),
            "diagnostics": state.idn_model.params.get("diagnostics", {}),
        },
        "cache": state.api_football.cache.stats(),
    }


# ---------------------------------------------------------------------------
# Indonesian Football (BRI Liga 1 & Liga 2) Endpoints
# ---------------------------------------------------------------------------

def _build_tsg_tags(
    h_short: str,
    a_short: str,
    h_tsg: dict[str, Any] | None,
    a_tsg: dict[str, Any] | None,
) -> list[dict[str, str]]:
    tags: list[dict[str, str]] = []
    if h_tsg:
        if (h_tsg.get("baseline_home_advantage") or 0) >= 0.42:
            tags.append({"label": f"{h_short} Fortress (γ +{h_tsg['baseline_home_advantage']:.2f})", "tone": "emerald"})
        if (h_tsg.get("goal_set_piece_pct") or 0) >= 34.0:
            tags.append({"label": f"{h_short} Set-Piece {h_tsg['goal_set_piece_pct']:.0f}%", "tone": "cobalt"})
        if (h_tsg.get("late_goal_conceded_pct") or 0) >= 38.0:
            tags.append({"label": f"{h_short} 75-90' Fragile ({h_tsg['late_goal_conceded_pct']:.0f}%)", "tone": "crimson"})
    if a_tsg:
        if (a_tsg.get("goal_set_piece_pct") or 0) >= 35.0:
            tags.append({"label": f"{a_short} Set-Piece {a_tsg['goal_set_piece_pct']:.0f}%", "tone": "cobalt"})
        if (a_tsg.get("late_goal_conceded_pct") or 0) >= 38.0:
            tags.append({"label": f"{a_short} 75-90' Fragile ({a_tsg['late_goal_conceded_pct']:.0f}%)", "tone": "crimson"})
    return tags


@app.get("/api/indonesia/matches")
async def list_indonesia_matches(
    status: str | None = Query(default=None, description="LIVE, SCHEDULED, FINISHED, or ANOMALY"),
    matchday: int | None = Query(default=None, ge=1, le=34, description="Filter by Pekan / Matchday"),
    include_liga2: bool = Query(default=False),
    limit: int = Query(default=40, ge=1, le=200),
) -> dict[str, Any]:
    conn = get_connection(DEFAULT_DB_PATH)
    try:
        seasons = (
            [ACTIVE_IDN_SEASON_ID, ACTIVE_IDN_LIGA2_SEASON_ID]
            if include_liga2
            else [ACTIVE_IDN_SEASON_ID]
        )
        s_ph = ",".join("?" for _ in seasons)
        clauses = [f"m.season_id IN ({s_ph})"]
        params: list[Any] = list(seasons)

        if status:
            st_upper = status.strip().upper()
            if st_upper == "ANOMALY":
                clauses.append("v.adjustment_id IS NOT NULL")
            else:
                statuses = [s.strip().upper() for s in st_upper.split(",") if s.strip()]
                ph = ",".join("?" for _ in statuses)
                clauses.append(f"m.status IN ({ph})")
                params.extend(statuses)

        if matchday is not None:
            clauses.append("m.matchday = ?")
            params.append(matchday)

        where_sql = "WHERE " + " AND ".join(clauses)
        rows = conn.execute(
            f"""
            SELECT
                m.match_id, m.season_id, m.matchday, m.match_date, m.status,
                m.home_score, m.away_score, m.referee,
                c.name AS competition_name, c.tier AS competition_tier,
                ht.team_id AS home_team_id, ht.name AS home_team_name,
                ht.short_name AS home_team_short, ht.stadium_name AS venue, ht.current_elo AS home_elo,
                ht.stadium_latitude AS home_lat, ht.stadium_longitude AS home_lon,
                at.team_id AS away_team_id, at.name AS away_team_name,
                at.short_name AS away_team_short, at.current_elo AS away_elo,
                at.stadium_latitude AS away_lat, at.stadium_longitude AS away_lon,
                p.prob_home_win, p.prob_draw, p.prob_away_win,
                p.expected_home_goals, p.expected_away_goals,
                p.home_advantage_gamma, p.score_dependence_rho,
                hs.xg AS actual_home_xg, as_.xg AS actual_away_xg,
                hs.ppda AS home_ppda, as_.ppda AS away_ppda,
                hs.field_tilt AS home_field_tilt, as_.field_tilt AS away_field_tilt,
                v.anomaly_type, v.video_highlight_url, v.affected_team_id,
                v.tactical_explanation, v.xg_adjustment_factor,
                (SELECT COUNT(*) FROM analyst_recommendation_cards rc WHERE rc.match_id = m.match_id) AS card_count
            FROM matches m
            JOIN seasons s ON s.season_id = m.season_id
            JOIN competitions c ON c.competition_id = s.competition_id
            JOIN teams ht ON ht.team_id = m.home_team_id
            JOIN teams at ON at.team_id = m.away_team_id
            LEFT JOIN match_predictions p ON p.match_id = m.match_id
            LEFT JOIN match_team_stats hs ON hs.match_id = m.match_id AND hs.is_home = 1
            LEFT JOIN match_team_stats as_ ON as_.match_id = m.match_id AND as_.is_home = 0
            LEFT JOIN match_video_adjustments v ON v.match_id = m.match_id
            {where_sql}
            ORDER BY
                CASE m.status WHEN 'LIVE' THEN 0 WHEN 'SCHEDULED' THEN 1 ELSE 2 END ASC,
                CASE WHEN m.status = 'FINISHED' THEN m.match_date END DESC,
                CASE WHEN m.status != 'FINISHED' THEN m.match_date END ASC
            LIMIT ?
            """,
            params + [limit],
        ).fetchall()

        tsg_rows = conn.execute(
            "SELECT * FROM tsg_tactical_priors WHERE season_name = ?",
            (ACTIVE_IDN_SEASON_NAME,),
        ).fetchall()
        tsg_map = {r["team_id"]: dict(r) for r in tsg_rows}

        counts_rows = conn.execute(
            """
            SELECT status, COUNT(*) AS cnt
            FROM matches
            WHERE season_id = ?
            GROUP BY status
            """,
            (ACTIVE_IDN_SEASON_ID,),
        ).fetchall()
        status_counts = {r["status"]: int(r["cnt"]) for r in counts_rows}
        md_rows = conn.execute(
            "SELECT DISTINCT matchday FROM matches WHERE season_id = ? ORDER BY matchday DESC",
            (ACTIVE_IDN_SEASON_ID,),
        ).fetchall()
        available_matchdays = [int(r["matchday"]) for r in md_rows]

        try:
            cache_meta = load_or_fetch_bri_super_league(force_refresh=False)
            source_label = cache_meta.get("source", "PT LIB / ILeague Official Portal")
            synced_wib = cache_meta.get("synced_at_wib")
        except Exception:
            source_label = "PT LIB / ILeague Official Portal"
            synced_wib = None

        matches = []
        for r in rows:
            d = dict(r)
            dist_km = haversine_km(d["home_lat"], d["home_lon"], d["away_lat"], d["away_lon"])
            t_comp = travel_compensation_gamma(dist_km)
            d["travel_distance_km"] = dist_km
            d["travel_compensation_gamma"] = t_comp
            d["travel_tag"] = travel_tag_for_distance(dist_km)

            h_tsg = tsg_map.get(d["home_team_id"])
            a_tsg = tsg_map.get(d["away_team_id"])
            d["home_formation"] = h_tsg["preferred_formation"] if h_tsg else "4-3-3"
            d["away_formation"] = a_tsg["preferred_formation"] if a_tsg else "4-3-3"
            d["tsg_tags"] = _build_tsg_tags(
                d["home_team_short"], d["away_team_short"], h_tsg, a_tsg
            )
            d["tsg_notes"] = {
                "home": h_tsg["tsg_notes"] if h_tsg else None,
                "away": a_tsg["tsg_notes"] if a_tsg else None,
            }
            d["has_video_diagnostic"] = bool(d["anomaly_type"])
            if not d["video_highlight_url"]:
                q = f"{d['home_team_name']}+vs+{d['away_team_name']}+BRI+Super+League+2026+highlights".replace(" ", "+")
                d["video_highlight_url"] = f"https://www.youtube.com/results?search_query={q}"
            matches.append(d)

        return {
            "league": ACTIVE_IDN_LEAGUE_NAME,
            "season_id": ACTIVE_IDN_SEASON_ID,
            "api_football_league_id": LIGA1_API_FOOTBALL_ID,
            "model_diagnostics": state.idn_model.params.get("diagnostics", {}),
            "schedule_summary": {
                "source": source_label,
                "synced_at_wib": synced_wib,
                "finished_count": status_counts.get("FINISHED", 0),
                "live_count": status_counts.get("LIVE", 0),
                "scheduled_count": status_counts.get("SCHEDULED", 0),
                "total_count": sum(status_counts.values()),
                "available_matchdays": available_matchdays,
            },
            "count": len(matches),
            "matches": matches,
        }
    finally:
        conn.close()


@app.get("/api/indonesia/sync/status")
async def get_indonesia_sync_status() -> dict[str, Any]:
    """Return metadata for the synced real PT LIB BRI Super League 2026/27 schedule & results."""
    meta = load_or_fetch_bri_super_league(force_refresh=False)
    return {
        "source": meta.get("source"),
        "source_url": meta.get("source_url"),
        "competition": meta.get("competition"),
        "season_id": meta.get("season_id"),
        "synced_at": meta.get("synced_at"),
        "synced_at_wib": meta.get("synced_at_wib"),
        "total_matches": meta.get("total_matches"),
        "finished_count": meta.get("finished_count"),
        "live_count": meta.get("live_count"),
        "scheduled_count": meta.get("scheduled_count"),
    }


@app.post("/api/indonesia/sync")
async def post_sync_indonesia_schedule() -> dict[str, Any]:
    """
    Live-sync BRI Super League 2026/27 completed results, ongoing LIVE matches,
    and upcoming schedule directly from PT LIB (`ligaindonesiabaru.com`),
    then refresh Hybrid Dixon-Coles forecasts.
    """
    try:
        result = await asyncio.to_thread(sync_live_schedule_from_ptlib, DEFAULT_DB_PATH, True)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Gagal sinkronisasi jadwal PT LIB: {exc}") from exc

    state.idn_model, _ = _fit_season_model(ACTIVE_IDN_SEASON_ID, use_tsg_and_video=True)
    state.fitted_at = datetime.now(timezone.utc).isoformat()
    return result


@app.get("/api/indonesia/matches/{match_id}/diagnostic")
async def get_indonesia_diagnostic(match_id: str) -> dict[str, Any]:
    try:
        return get_indonesia_match_diagnostic(match_id, DEFAULT_DB_PATH)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/indonesia/matches/{match_id}/analysis")
async def get_indonesia_match_analysis(match_id: str) -> dict[str, Any]:
    """
    Post-Match Root-Cause Analyzer:
    Returns GF vs xG & GA vs xGA divergence, PPDA & Field Tilt,
    automated coaching recommendation cards, TSG context, and video highlight URL.
    """
    try:
        diag = get_indonesia_match_diagnostic(match_id, DEFAULT_DB_PATH)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    conn = get_connection(DEFAULT_DB_PATH)
    try:
        card_rows = conn.execute(
            """
            SELECT rc.*, t.name AS team_name, t.short_name AS team_short
            FROM analyst_recommendation_cards rc
            JOIN teams t ON t.team_id = rc.team_id
            WHERE rc.match_id = ?
            ORDER BY CASE rc.severity WHEN 'CRITICAL' THEN 0 WHEN 'WARNING' THEN 1 ELSE 2 END, rc.card_id ASC
            """,
            (match_id,),
        ).fetchall()
        cards = [dict(r) for r in card_rows]
    finally:
        conn.close()

    hs = diag["home_team"]["stats"]
    as_ = diag["away_team"]["stats"]
    h_score = diag["home_team"]["score"]
    a_score = diag["away_team"]["score"]

    divergence = None
    if hs and as_ and h_score is not None and a_score is not None:
        divergence = {
            "home": {
                "gf": h_score,
                "xg": round(float(hs["xg"]), 2),
                "gf_minus_xg": round(h_score - float(hs["xg"]), 2),
                "ga": a_score,
                "xga": round(float(hs["xga"]), 2),
                "ga_minus_xga": round(a_score - float(hs["xga"]), 2),
                "shots_total": hs["shots_total"],
                "shots_on_target": hs["shots_on_target"],
                "fouls": hs["fouls"],
                "ppda": round(float(hs["ppda"]), 2),
                "field_tilt": round(float(hs["field_tilt"]), 1),
            },
            "away": {
                "gf": a_score,
                "xg": round(float(as_["xg"]), 2),
                "gf_minus_xg": round(a_score - float(as_["xg"]), 2),
                "ga": h_score,
                "xga": round(float(as_["xga"]), 2),
                "ga_minus_xga": round(h_score - float(as_["xga"]), 2),
                "shots_total": as_["shots_total"],
                "shots_on_target": as_["shots_on_target"],
                "fouls": as_["fouls"],
                "ppda": round(float(as_["ppda"]), 2),
                "field_tilt": round(float(as_["field_tilt"]), 1),
            },
        }

    return {
        **diag,
        "divergence": divergence,
        "tactical_cards": cards,
        "video_highlight_url": diag["video_diagnostic"]["video_highlight_url"],
    }


@app.post("/api/indonesia/matches/ingest")
async def post_ingest_indonesia_match(payload: MatchIngestRequest) -> dict[str, Any]:
    """
    Ingest a completed Liga 1 match score & stats payload, immediately recalculate
    Hybrid Dixon-Coles (xi=0.0019), and return automated coaching recommendation cards.
    """
    try:
        result = ingest_match_result(
            payload.model_dump(exclude_none=True),
            db_name=DEFAULT_DB_PATH,
            recalculate_model=True,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    # Refresh in-memory BRI Super League Dixon-Coles model so subsequent predictions reflect new result
    state.idn_model, _ = _fit_season_model(ACTIVE_IDN_SEASON_ID, use_tsg_and_video=True)
    state.fitted_at = datetime.now(timezone.utc).isoformat()
    return result


@app.get("/api/indonesia/tactics/opposition/{team_id}")
async def get_indonesia_opposition_matrix(team_id: str) -> dict[str, Any]:
    """
    Opposition Scouting & Late-Goal Vulnerability Matrix:
    Returns 15-minute conceded breakdown (0-15' .. 75-90'), preferred formation,
    TSG benchmarks, danger zones, and time-decayed recent form.
    """
    try:
        return get_opposition_scouting_matrix(team_id.upper(), DEFAULT_DB_PATH)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/indonesia/scouting/u23")
async def indonesia_scouting_u23(
    position: str | None = Query(default=None, description="FW, AM, MF, DF, or ALL"),
    team_id: str | None = Query(default=None),
    max_age: float = Query(default=24.0, ge=16.0, le=26.0),
    search: str | None = Query(default=None),
    sort_by: str = Query(default="undervalued_score"),
) -> dict[str, Any]:
    players = get_indonesia_u23_scouting(
        position=position,
        team_id=team_id,
        max_age=max_age,
        search=search,
        sort_by=sort_by,
        db_name=DEFAULT_DB_PATH,
    )
    return {
        "league": f"{ACTIVE_IDN_LEAGUE_NAME} & Pegadaian Championship",
        "eligibility_cutoff": "birth_date >= 2003-01-01",
        "formula": "(Minutes Ratio * SPADL Performance) / Market Value",
        "count": len(players),
        "players": players,
    }


@app.get("/api/indonesia/teams")
async def list_indonesia_teams() -> dict[str, Any]:
    conn = get_connection(DEFAULT_DB_PATH)
    try:
        rows = conn.execute(
            """
            SELECT
                t.team_id, t.name, t.short_name, t.stadium_name, t.current_elo,
                tp.preferred_formation, tp.goal_open_play_pct, tp.goal_set_piece_pct,
                tp.late_goal_conceded_pct, tp.baseline_home_advantage, tp.tsg_notes,
                COUNT(m.match_id) AS matches_played,
                COALESCE(ROUND(AVG(CASE WHEN m.match_id IS NOT NULL THEN s.xg END), 2), 0) AS avg_xg,
                COALESCE(ROUND(AVG(CASE WHEN m.match_id IS NOT NULL THEN s.xga END), 2), 0) AS avg_xga,
                COALESCE(ROUND(AVG(CASE WHEN m.match_id IS NOT NULL THEN s.ppda END), 2), 0) AS avg_ppda,
                COALESCE(ROUND(AVG(CASE WHEN m.match_id IS NOT NULL THEN s.field_tilt END), 1), 0) AS avg_field_tilt,
                COALESCE(ROUND(AVG(CASE WHEN m.match_id IS NOT NULL THEN s.possession_pct END), 1), 0) AS avg_possession,
                COALESCE(SUM(CASE WHEN m.match_id IS NOT NULL AND ((s.is_home = 1 AND m.home_score > m.away_score)
                           OR (s.is_home = 0 AND m.away_score > m.home_score)) THEN 1 ELSE 0 END), 0) AS wins,
                COALESCE(SUM(CASE WHEN m.match_id IS NOT NULL AND m.home_score = m.away_score THEN 1 ELSE 0 END), 0) AS draws,
                COALESCE(SUM(CASE WHEN m.match_id IS NOT NULL AND ((s.is_home = 1 AND m.home_score < m.away_score)
                           OR (s.is_home = 0 AND m.away_score < m.home_score)) THEN 1 ELSE 0 END), 0) AS losses,
                COALESCE(SUM(CASE WHEN m.match_id IS NOT NULL AND ((s.is_home = 1 AND m.home_score > m.away_score)
                           OR (s.is_home = 0 AND m.away_score > m.home_score)) THEN 3
                         WHEN m.match_id IS NOT NULL AND m.home_score = m.away_score THEN 1
                         ELSE 0 END), 0) AS points,
                COALESCE(SUM(CASE WHEN m.match_id IS NOT NULL THEN (CASE WHEN s.is_home = 1 THEN m.home_score ELSE m.away_score END) ELSE 0 END), 0) AS goals_for,
                COALESCE(SUM(CASE WHEN m.match_id IS NOT NULL THEN (CASE WHEN s.is_home = 1 THEN m.away_score ELSE m.home_score END) ELSE 0 END), 0) AS goals_against
            FROM teams t
            JOIN tsg_tactical_priors tp ON tp.team_id = t.team_id AND tp.season_name = ?
            LEFT JOIN match_team_stats s ON s.team_id = t.team_id
            LEFT JOIN matches m ON m.match_id = s.match_id AND m.status = 'FINISHED' AND m.season_id = ?
            GROUP BY t.team_id
            ORDER BY points DESC, (goals_for - goals_against) DESC, goals_for DESC
            """,
            (ACTIVE_IDN_SEASON_NAME, ACTIVE_IDN_SEASON_ID),
        ).fetchall()
        flagged = set(state.idn_model.params.get("diagnostics", {}).get("late_conceded_flagged_teams", []))
        point_deductions = {"JAVA": -2, "ISENMULANG": -2}
        teams = []
        for r in rows:
            d = dict(r)
            tid = d["team_id"]
            ded = point_deductions.get(tid, 0)
            d["point_deduction"] = ded
            d["points"] = max(0, int(d["points"]) + ded)
            d["goal_diff"] = int(d["goals_for"]) - int(d["goals_against"])
            d["attack_alpha"] = round(state.idn_model.params.get("alpha", {}).get(tid, 1.0), 3)
            d["defense_beta"] = round(state.idn_model.params.get("beta", {}).get(tid, -0.8), 3)
            d["late_goal_alert"] = tid in flagged
            teams.append(d)
        teams.sort(key=lambda x: (-x["points"], -x["goal_diff"], -x["goals_for"], x["name"]))
        for rank, t in enumerate(teams, start=1):
            t["rank"] = rank
        return {"season": ACTIVE_IDN_LEAGUE_NAME, "count": len(teams), "teams": teams}
    finally:
        conn.close()


@app.get("/api/indonesia/teams/{team_id}/tactics")
async def get_indonesia_team_tactics(team_id: str) -> dict[str, Any]:
    tid = team_id.upper()
    try:
        base = get_team_tactical_diagnostics(tid, DEFAULT_DB_PATH)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    conn = get_connection(DEFAULT_DB_PATH)
    try:
        row = conn.execute(
            "SELECT * FROM tsg_tactical_priors WHERE team_id = ? LIMIT 1", (tid,)
        ).fetchone()
        base["tsg_prior"] = dict(row) if row else None
    finally:
        conn.close()
    return base


@app.post("/api/indonesia/simulate")
async def simulate_indonesia_match(payload: SimulateRequest) -> dict[str, Any]:
    if payload.home_team_id == payload.away_team_id:
        raise HTTPException(status_code=400, detail="Home and away clubs must be distinct.")
    try:
        pred = state.idn_model.predict_scoreline_matrix(
            payload.home_team_id, payload.away_team_id, display_max_goals=4
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    conn = get_connection(DEFAULT_DB_PATH)
    try:
        ht = conn.execute(
            "SELECT team_id, name, short_name, current_elo, stadium_name FROM teams WHERE team_id = ?",
            (payload.home_team_id,),
        ).fetchone()
        at = conn.execute(
            "SELECT team_id, name, short_name, current_elo FROM teams WHERE team_id = ?",
            (payload.away_team_id,),
        ).fetchone()
    finally:
        conn.close()

    return {
        "home_team": dict(ht) if ht else {"team_id": payload.home_team_id},
        "away_team": dict(at) if at else {"team_id": payload.away_team_id},
        "prediction": pred,
    }


@app.post("/api/indonesia/inplay-calc")
async def calculate_indonesia_inplay(payload: InPlayCalcRequest) -> dict[str, Any]:
    """
    Stateless In-Play Dixon-Coles calculator for Manual Live Analyst Tracker.
    Computes live Win/Draw/Loss probabilities conditioned on user-logged scoreline,
    elapsed minute (0-90), and red-card adjustments — zero external live scraping.
    """
    h_id = payload.home_team_id.upper()
    a_id = payload.away_team_id.upper()
    if h_id == a_id:
        raise HTTPException(status_code=400, detail="Home and away clubs must be distinct.")

    minute = max(0, min(90, int(payload.minute)))
    hg = max(0, int(payload.home_goals))
    ag = max(0, int(payload.away_goals))
    h_red = max(0, min(4, int(payload.home_red_cards)))
    a_red = max(0, min(4, int(payload.away_red_cards)))

    try:
        pre = state.idn_model.predict_match_probabilities(h_id, a_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    rem_frac = max(0.0, (90.0 - minute) / 90.0)
    if rem_frac <= 1e-6:
        in_play = {
            "prob_home_win": 1.0 if hg > ag else 0.0,
            "prob_draw": 1.0 if hg == ag else 0.0,
            "prob_away_win": 1.0 if ag > hg else 0.0,
            "remaining_expected_home_goals": 0.0,
            "remaining_expected_away_goals": 0.0,
        }
    else:
        # Red-card impact scaling: losing a player reduces attack (0.72x) & raises opponent rate (1.25x)
        h_mult = (0.72 ** h_red) * (1.25 ** a_red)
        a_mult = (0.72 ** a_red) * (1.25 ** h_red)
        rem_lam = max(0.01, pre["expected_home_goals"] * rem_frac * h_mult)
        rem_mu = max(0.01, pre["expected_away_goals"] * rem_frac * a_mult)
        rem_rho = pre["score_dependence_rho"] * rem_frac

        mat = state.idn_model._build_score_matrix(rem_lam, rem_mu, rem_rho, max_goals=8)
        hw = dr = aw = 0.0
        for dh in range(mat.shape[0]):
            for da in range(mat.shape[1]):
                p = float(mat[dh, da])
                fh, fa = hg + dh, ag + da
                if fh > fa:
                    hw += p
                elif fh == fa:
                    dr += p
                else:
                    aw += p
        in_play = {
            "prob_home_win": round(hw, 4),
            "prob_draw": round(dr, 4),
            "prob_away_win": round(aw, 4),
            "remaining_expected_home_goals": round(rem_lam, 3),
            "remaining_expected_away_goals": round(rem_mu, 3),
        }

    return {
        "home_team_id": h_id,
        "away_team_id": a_id,
        "minute": minute,
        "score": f"{hg}-{ag}",
        "red_cards": {"home": h_red, "away": a_red},
        "pre_match": {
            "prob_home_win": pre["prob_home_win"],
            "prob_draw": pre["prob_draw"],
            "prob_away_win": pre["prob_away_win"],
            "expected_home_goals": pre["expected_home_goals"],
            "expected_away_goals": pre["expected_away_goals"],
        },
        "in_play": in_play,
    }


@app.get("/api/indonesia/featured-match/status")
async def get_featured_match_status(
    force: bool = Query(default=False, description="Trigger manual check (still respects 90s TTL & 95/day cap)"),
) -> dict[str, Any]:
    """
    Single-Match Weekly Auto-Tracker status & guarded 90-second API-Football polling.
    Uses 0 requests outside the active match window and auto-ingests final score at FT.
    """
    result = await poll_featured_match(state.idn_model, force_poll=force, db_name=DEFAULT_DB_PATH)
    if result.get("auto_ingested"):
        state.idn_model, _ = _fit_season_model(ACTIVE_IDN_SEASON_ID, use_tsg_and_video=True)
        state.fitted_at = datetime.now(timezone.utc).isoformat()
    return result


@app.post("/api/indonesia/featured-match/select")
async def post_select_featured_match(payload: FeaturedMatchSelectRequest) -> dict[str, Any]:
    """Choose the single weekly Featured Match ('Big Match of the Week') to auto-track."""
    try:
        set_featured_match(
            match_id=payload.match_id,
            api_football_fixture_id=payload.api_football_fixture_id,
            auto_enabled=payload.auto_enabled,
            db_name=DEFAULT_DB_PATH,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return await poll_featured_match(state.idn_model, force_poll=False, db_name=DEFAULT_DB_PATH)


@app.post("/api/indonesia/featured-match/config")
async def post_featured_match_config(payload: ApiKeyConfigRequest) -> dict[str, Any]:
    """Save or clear the user's personal free API-Football key locally (0600 file permissions)."""
    if payload.clear:
        clear_api_football_key()
        return {"configured": False, "api_key_masked": None, "message": "API Key dihapus."}
    if not payload.api_key:
        raise HTTPException(status_code=400, detail="Masukkan API Key dari dashboard.api-football.com.")
    try:
        masked = save_api_football_key(payload.api_key)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "configured": True,
        "api_key_masked": masked,
        "message": "API Key tersimpan aman secara lokal. Auto-Tracker 1 laga/pekan siap digunakan!",
    }


# ---------------------------------------------------------------------------
# Existing Platform REST Endpoints (Preserved for Backward Compatibility)
# ---------------------------------------------------------------------------

@app.get("/api/matches")
async def list_matches(
    status: str | None = Query(default=None, description="LIVE, SCHEDULED, or FINISHED"),
    matchday: int | None = Query(default=None),
    season_id: str | None = Query(default="EPL_2025_26"),
    limit: int = Query(default=24, ge=1, le=200),
) -> dict[str, Any]:
    conn = get_connection(DEFAULT_DB_PATH)
    try:
        clauses = []
        params: list[Any] = []
        if season_id and season_id.upper() != "ALL":
            clauses.append("m.season_id = ?")
            params.append(season_id)
        if status:
            statuses = [s.strip().upper() for s in status.split(",") if s.strip()]
            placeholders = ",".join("?" for _ in statuses)
            clauses.append(f"m.status IN ({placeholders})")
            params.extend(statuses)
        if matchday is not None:
            clauses.append("m.matchday = ?")
            params.append(matchday)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT
                m.match_id, m.season_id, m.matchday, m.match_date, m.status,
                m.home_score, m.away_score, m.referee,
                ht.team_id AS home_team_id, ht.name AS home_team_name,
                ht.short_name AS home_team_short, ht.stadium_name AS venue, ht.current_elo AS home_elo,
                at.team_id AS away_team_id, at.name AS away_team_name,
                at.short_name AS away_team_short, at.current_elo AS away_elo,
                p.prob_home_win, p.prob_draw, p.prob_away_win,
                p.expected_home_goals, p.expected_away_goals,
                p.home_attack_alpha, p.away_attack_alpha,
                p.home_defense_beta, p.away_defense_beta,
                hs.xg AS actual_home_xg, as_.xg AS actual_away_xg
            FROM matches m
            JOIN teams ht ON ht.team_id = m.home_team_id
            JOIN teams at ON at.team_id = m.away_team_id
            LEFT JOIN match_predictions p ON p.match_id = m.match_id
            LEFT JOIN match_team_stats hs ON hs.match_id = m.match_id AND hs.is_home = 1
            LEFT JOIN match_team_stats as_ ON as_.match_id = m.match_id AND as_.is_home = 0
            {where_sql}
            ORDER BY
                CASE m.status WHEN 'LIVE' THEN 0 WHEN 'SCHEDULED' THEN 1 ELSE 2 END ASC,
                CASE WHEN m.status = 'FINISHED' THEN m.match_date END DESC,
                CASE WHEN m.status != 'FINISHED' THEN m.match_date END ASC
            LIMIT ?
        """
        params.append(limit)
        rows = conn.execute(sql, params).fetchall()
        matches = [dict(r) for r in rows]
        return {"count": len(matches), "matches": matches}
    finally:
        conn.close()


@app.get("/api/predictions/{match_id}")
async def get_match_prediction(match_id: str) -> dict[str, Any]:
    conn = get_connection(DEFAULT_DB_PATH)
    try:
        row = conn.execute(
            """
            SELECT m.*,
                   ht.name AS home_team_name, ht.short_name AS home_team_short,
                   ht.stadium_name AS venue, ht.current_elo AS home_elo,
                   at.name AS away_team_name, at.short_name AS away_team_short,
                   at.current_elo AS away_elo
            FROM matches m
            JOIN teams ht ON ht.team_id = m.home_team_id
            JOIN teams at ON at.team_id = m.away_team_id
            WHERE m.match_id = ?
            """,
            (match_id,),
        ).fetchone()
    finally:
        conn.close()

    if not row:
        raise HTTPException(status_code=404, detail=f"Match {match_id} not found")

    model = _model_for_team(row["home_team_id"])
    try:
        dc_full = model.predict_scoreline_matrix(
            row["home_team_id"], row["away_team_id"], display_max_goals=4
        )
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "match_id": row["match_id"],
        "matchday": row["matchday"],
        "match_date": row["match_date"],
        "status": row["status"],
        "venue": row["venue"],
        "referee": row["referee"],
        "home_score": row["home_score"],
        "away_score": row["away_score"],
        "home_team": {
            "team_id": row["home_team_id"],
            "name": row["home_team_name"],
            "short_name": row["home_team_short"],
            "elo": row["home_elo"],
        },
        "away_team": {
            "team_id": row["away_team_id"],
            "name": row["away_team_name"],
            "short_name": row["away_team_short"],
            "elo": row["away_elo"],
        },
        "prediction": dc_full,
    }


@app.post("/api/predictions/simulate")
async def simulate_matchup(payload: SimulateRequest) -> dict[str, Any]:
    if payload.home_team_id == payload.away_team_id:
        raise HTTPException(status_code=400, detail="Home and away teams must be distinct.")
    model = _model_for_team(payload.home_team_id)
    try:
        pred = model.predict_scoreline_matrix(
            payload.home_team_id, payload.away_team_id, display_max_goals=4
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    conn = get_connection(DEFAULT_DB_PATH)
    try:
        ht = conn.execute(
            "SELECT team_id, name, short_name, current_elo, stadium_name FROM teams WHERE team_id = ?",
            (payload.home_team_id,),
        ).fetchone()
        at = conn.execute(
            "SELECT team_id, name, short_name, current_elo FROM teams WHERE team_id = ?",
            (payload.away_team_id,),
        ).fetchone()
    finally:
        conn.close()

    return {
        "home_team": dict(ht) if ht else {"team_id": payload.home_team_id},
        "away_team": dict(at) if at else {"team_id": payload.away_team_id},
        "prediction": pred,
    }


@app.get("/api/teams")
async def list_teams() -> dict[str, Any]:
    conn = get_connection(DEFAULT_DB_PATH)
    try:
        rows = conn.execute(
            """
            SELECT
                t.team_id, t.name, t.short_name, t.stadium_name, t.current_elo,
                COUNT(s.stat_id) AS matches_played,
                ROUND(AVG(s.xg), 2) AS avg_xg,
                ROUND(AVG(s.xga), 2) AS avg_xga,
                ROUND(AVG(s.ppda), 2) AS avg_ppda,
                ROUND(AVG(s.field_tilt), 1) AS avg_field_tilt,
                ROUND(AVG(s.possession_pct), 1) AS avg_possession,
                SUM(CASE WHEN (s.is_home = 1 AND m.home_score > m.away_score)
                           OR (s.is_home = 0 AND m.away_score > m.home_score) THEN 3
                         WHEN m.home_score = m.away_score THEN 1
                         ELSE 0 END) AS points,
                SUM(CASE WHEN s.is_home = 1 THEN m.home_score ELSE m.away_score END) AS goals_for,
                SUM(CASE WHEN s.is_home = 1 THEN m.away_score ELSE m.home_score END) AS goals_against
            FROM teams t
            JOIN match_team_stats s ON s.team_id = t.team_id
            JOIN matches m ON m.match_id = s.match_id AND m.status = 'FINISHED' AND m.season_id = 'EPL_2025_26'
            GROUP BY t.team_id
            ORDER BY points DESC, (goals_for - goals_against) DESC
            """
        ).fetchall()
        teams = []
        for r in rows:
            d = dict(r)
            tid = d["team_id"]
            d["attack_alpha"] = round(state.dc_model.params.get("alpha", {}).get(tid, 1.0), 3)
            d["defense_beta"] = round(state.dc_model.params.get("beta", {}).get(tid, -0.8), 3)
            teams.append(d)
        return {"count": len(teams), "teams": teams}
    finally:
        conn.close()


@app.get("/api/teams/{team_id}/tactics")
async def get_team_tactics(team_id: str) -> dict[str, Any]:
    try:
        return get_team_tactical_diagnostics(team_id.upper(), DEFAULT_DB_PATH)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/scouting/u23")
async def scouting_u23(
    position: str | None = Query(default=None, description="FW, AM, MF, DF, or ALL"),
    max_age: float = Query(default=23.9, ge=16.0, le=30.0),
    max_market_value: float | None = Query(default=None),
    min_xt: float | None = Query(default=None),
    team_id: str | None = Query(default=None),
    search: str | None = Query(default=None),
    sort_by: str = Query(default="scouting_index"),
) -> dict[str, Any]:
    players = get_u23_scouting_report(
        position=position,
        max_age=max_age,
        max_market_value_m=max_market_value,
        min_xt=min_xt,
        team_id=team_id,
        search=search,
        sort_by=sort_by,
        db_name=DEFAULT_DB_PATH,
    )
    return {"count": len(players), "players": players}


@app.get("/api/connectors/status")
async def connectors_status() -> dict[str, Any]:
    live_probe = await state.api_football.fetch_live_fixtures(league_id=LIGA1_API_FOOTBALL_ID)
    return {
        "api_football": {
            "league_id": LIGA1_API_FOOTBALL_ID,
            "league_name": "BRI Liga 1 Indonesia",
            "live_api_configured": state.api_football.is_live_configured,
            "cache": state.api_football.cache.stats(),
            "last_probe_source": live_probe["source"],
            "fixture_count": len(live_probe["data"]),
        },
        "soccerdata": state.soccerdata.status(),
        "tsg_pt_lib": {
            "source": "Technical Study Group (TSG) PT LIB Technical Report",
            "priors_loaded": len(state.idn_model.teams),
            "late_conceded_flagged": state.idn_model.params.get("diagnostics", {}).get("late_conceded_flagged_teams", []),
        },
    }


@app.get("/api/connectors/resolve/{identifier}")
async def resolve_entity(identifier: str) -> dict[str, Any]:
    resolved = state.entity_resolver.resolve(identifier)
    if not resolved:
        raise HTTPException(status_code=404, detail=f"No entity mapping found for '{identifier}'")
    return resolved


# ---------------------------------------------------------------------------
# Real-Time Live Match Simulation WebSocket (/ws/live-match)
# ---------------------------------------------------------------------------

def _load_match_context(match_id: str | None = None) -> dict[str, Any]:
    conn = get_connection(DEFAULT_DB_PATH)
    try:
        if match_id:
            row = conn.execute(
                """
                SELECT m.match_id, m.season_id, m.matchday, m.status, m.home_score, m.away_score, m.referee,
                       ht.team_id AS home_id, ht.name AS home_name, ht.short_name AS home_short, ht.stadium_name AS venue,
                       at.team_id AS away_id, at.name AS away_name, at.short_name AS away_short
                FROM matches m
                JOIN teams ht ON ht.team_id = m.home_team_id
                JOIN teams at ON at.team_id = m.away_team_id
                WHERE m.match_id = ?
                """,
                (match_id,),
            ).fetchone()
        else:
            row = conn.execute(
                """
                SELECT m.match_id, m.season_id, m.matchday, m.status, m.home_score, m.away_score, m.referee,
                       ht.team_id AS home_id, ht.name AS home_name, ht.short_name AS home_short, ht.stadium_name AS venue,
                       at.team_id AS away_id, at.name AS away_name, at.short_name AS away_short
                FROM matches m
                JOIN teams ht ON ht.team_id = m.home_team_id
                JOIN teams at ON at.team_id = m.away_team_id
                WHERE m.season_id = ? AND m.status IN ('LIVE', 'SCHEDULED')
                ORDER BY CASE m.status WHEN 'LIVE' THEN 0 ELSE 1 END, m.match_date ASC
                LIMIT 1
                """,
                (ACTIVE_IDN_SEASON_ID,),
            ).fetchone()

        if not row:
            raise KeyError("No active match available")

        h_players = [
            r["name"]
            for r in conn.execute(
                "SELECT name FROM players WHERE current_team_id = ?", (row["home_id"],)
            ).fetchall()
        ]
        a_players = [
            r["name"]
            for r in conn.execute(
                "SELECT name FROM players WHERE current_team_id = ?", (row["away_id"],)
            ).fetchall()
        ]
        return {
            **dict(row),
            "home_players": h_players or [f"{row['home_name']} Forward"],
            "away_players": a_players or [f"{row['away_name']} Forward"],
        }
    finally:
        conn.close()


@app.websocket("/ws/live-match")
async def websocket_live_match(websocket: WebSocket) -> None:
    await websocket.accept()
    try:
        ctx = _load_match_context()
    except KeyError:
        await websocket.send_json({"error": "No matches available in database."})
        await websocket.close()
        return

    def init_sim_state(match_ctx: dict[str, Any]) -> dict[str, Any]:
        model = _model_for_team(match_ctx["home_id"])
        is_already_live = match_ctx["status"] == "LIVE"
        start_min = 38 if is_already_live else 1
        h_score = int(match_ctx["home_score"] or 0) if is_already_live else 0
        a_score = int(match_ctx["away_score"] or 0) if is_already_live else 0
        base_pred = model.predict_match_probabilities(
            match_ctx["home_id"], match_ctx["away_id"]
        )
        seed_events = []
        if is_already_live:
            seed_events = [
                {
                    "minute": 19,
                    "type": "GOAL",
                    "team": match_ctx["home_short"],
                    "side": "home",
                    "player": match_ctx["home_players"][0],
                    "xg_delta": 0.31,
                    "detail": f"Set-piece near-post header ({match_ctx['home_short']} 1-0)",
                },
                {
                    "minute": 32,
                    "type": "GOAL",
                    "team": match_ctx["away_short"],
                    "side": "away",
                    "player": match_ctx["away_players"][0],
                    "xg_delta": 0.27,
                    "detail": f"Quick transition cut-back ({match_ctx['home_short']} 1-1)",
                },
            ]
        return {
            "ctx": match_ctx,
            "model": model,
            "minute": start_min,
            "home_score": h_score,
            "away_score": a_score,
            "home_xg": round(base_pred["expected_home_goals"] * (start_min / 90.0), 2),
            "away_xg": round(base_pred["expected_away_goals"] * (start_min / 90.0), 2),
            "home_shots": 6 if is_already_live else 0,
            "away_shots": 4 if is_already_live else 0,
            "home_ppda": 8.9,
            "away_ppda": 9.6,
            "base_pred": base_pred,
            "events": seed_events,
            "paused": False,
            "speed": 1,
        }

    sim = init_sim_state(ctx)
    rng = random.Random()

    def build_frame(s: dict[str, Any]) -> dict[str, Any]:
        c = s["ctx"]
        in_play = s["model"].predict_in_play_probabilities(
            c["home_id"], c["away_id"], s["home_score"], s["away_score"], s["minute"]
        )
        status_label = "FT" if s["minute"] >= 90 else ("HT" if s["minute"] == 45 else "LIVE")
        return {
            "type": "match_tick",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "match_id": c["match_id"],
            "matchday": c["matchday"],
            "venue": c["venue"],
            "referee": c["referee"],
            "status": status_label,
            "paused": s["paused"],
            "speed": s["speed"],
            "minute": s["minute"],
            "home_team": {
                "team_id": c["home_id"],
                "name": c["home_name"],
                "short_name": c["home_short"],
                "score": s["home_score"],
                "xg": round(s["home_xg"], 2),
                "shots": s["home_shots"],
                "live_ppda": round(s["home_ppda"], 1),
            },
            "away_team": {
                "team_id": c["away_id"],
                "name": c["away_name"],
                "short_name": c["away_short"],
                "score": s["away_score"],
                "xg": round(s["away_xg"], 2),
                "shots": s["away_shots"],
                "live_ppda": round(s["away_ppda"], 1),
            },
            "probabilities": {
                "pre_match": {
                    "prob_home_win": s["base_pred"]["prob_home_win"],
                    "prob_draw": s["base_pred"]["prob_draw"],
                    "prob_away_win": s["base_pred"]["prob_away_win"],
                    "expected_home_goals": s["base_pred"]["expected_home_goals"],
                    "expected_away_goals": s["base_pred"]["expected_away_goals"],
                },
                "in_play": in_play,
            },
            "events": s["events"][-10:],
        }

    await websocket.send_json(build_frame(sim))

    try:
        while True:
            tick_interval = max(0.35, 1.8 / max(sim["speed"], 1))
            try:
                raw_msg = await asyncio.wait_for(websocket.receive_json(), timeout=tick_interval)
                action = raw_msg.get("action")
                if action == "toggle_pause":
                    sim["paused"] = not sim["paused"]
                    await websocket.send_json(build_frame(sim))
                elif action == "set_speed":
                    sim["speed"] = max(1, min(int(raw_msg.get("speed", 1)), 5))
                    await websocket.send_json(build_frame(sim))
                elif action == "reset":
                    sim = init_sim_state(sim["ctx"])
                    await websocket.send_json(build_frame(sim))
                elif action == "select_match" and raw_msg.get("match_id"):
                    try:
                        sim = init_sim_state(_load_match_context(raw_msg["match_id"]))
                    except KeyError:
                        pass
                    await websocket.send_json(build_frame(sim))
                continue
            except asyncio.TimeoutError:
                pass

            if sim["paused"] or sim["minute"] >= 90:
                continue

            sim["minute"] += 1
            c = sim["ctx"]
            # Liga 1 TSG insight: elevated goal volatility after minute 75
            late_boost = 1.32 if sim["minute"] >= 75 else 1.0
            p_goal_h = (sim["base_pred"]["expected_home_goals"] / 90.0) * late_boost
            p_goal_a = (sim["base_pred"]["expected_away_goals"] / 90.0) * late_boost
            roll = rng.random()

            if roll < p_goal_h:
                sim["home_score"] += 1
                sim["home_shots"] += 1
                xg_ev = round(rng.uniform(0.18, 0.48), 2)
                sim["home_xg"] += xg_ev
                scorer = rng.choice(c["home_players"])
                sim["events"].append(
                    {
                        "minute": sim["minute"],
                        "type": "GOAL",
                        "team": c["home_short"],
                        "side": "home",
                        "player": scorer,
                        "xg_delta": xg_ev,
                        "detail": f"GOAL! {scorer} converts {'late 75+ minute' if sim['minute'] >= 75 else 'set-piece'} strike ({sim['home_score']}-{sim['away_score']})",
                    }
                )
            elif roll < p_goal_h + p_goal_a:
                sim["away_score"] += 1
                sim["away_shots"] += 1
                xg_ev = round(rng.uniform(0.16, 0.44), 2)
                sim["away_xg"] += xg_ev
                scorer = rng.choice(c["away_players"])
                sim["events"].append(
                    {
                        "minute": sim["minute"],
                        "type": "GOAL",
                        "team": c["away_short"],
                        "side": "away",
                        "player": scorer,
                        "xg_delta": xg_ev,
                        "detail": f"GOAL! {scorer} strikes on transition ({sim['home_score']}-{sim['away_score']})",
                    }
                )
            elif roll < p_goal_h + p_goal_a + p_goal_h * 4.5:
                sim["home_shots"] += 1
                xg_ev = round(rng.uniform(0.05, 0.22), 2)
                sim["home_xg"] += xg_ev
                if xg_ev >= 0.16:
                    player = rng.choice(c["home_players"])
                    sim["events"].append(
                        {
                            "minute": sim["minute"],
                            "type": "BIG_CHANCE",
                            "team": c["home_short"],
                            "side": "home",
                            "player": player,
                            "xg_delta": xg_ev,
                            "detail": f"Set-piece threat ({xg_ev:.2f} xG) from {player}",
                        }
                    )
            elif roll < p_goal_h + p_goal_a + (p_goal_h + p_goal_a) * 4.5:
                sim["away_shots"] += 1
                xg_ev = round(rng.uniform(0.05, 0.20), 2)
                sim["away_xg"] += xg_ev
                if xg_ev >= 0.16:
                    player = rng.choice(c["away_players"])
                    sim["events"].append(
                        {
                            "minute": sim["minute"],
                            "type": "BIG_CHANCE",
                            "team": c["away_short"],
                            "side": "away",
                            "player": player,
                            "xg_delta": xg_ev,
                            "detail": f"Counter chance ({xg_ev:.2f} xG) led by {player}",
                        }
                    )

            sim["home_ppda"] = max(5.8, min(17.5, sim["home_ppda"] + rng.uniform(-0.22, 0.22)))
            sim["away_ppda"] = max(5.8, min(17.5, sim["away_ppda"] + rng.uniform(-0.22, 0.22)))
            await websocket.send_json(build_frame(sim))
    except WebSocketDisconnect:
        return


@app.api_route("/", methods=["GET", "HEAD"], response_class=HTMLResponse, include_in_schema=False)
async def serve_dashboard() -> HTMLResponse:
    """Serve the standalone FootyAnalytics Indonesia: Liga 1 & Liga 2 Tactical Hub."""
    return HTMLResponse(content=DASHBOARD_HTML)
