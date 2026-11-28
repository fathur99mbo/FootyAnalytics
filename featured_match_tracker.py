"""
Single-Match Weekly Auto-Tracker ("Big Match of the Week") using Official API-Football Free Tier.

Designed strictly to stay well inside API-Football's official Free Tier (100 req/day):
  - Tracks ONLY ONE user-selected BRI Super League match per week (`featured_match_id`).
  - Zero external requests outside the active match window (`kickoff - 10m` to `kickoff + 150m`).
  - Hard 90-second TTL cache between upstream calls (<= ~75 requests for a full match,
    regardless of how many browser tabs are viewing the dashboard).
  - Hard daily safety ceiling (`MAX_DAILY_REQUESTS = 95`) so free-tier quota is never breached.
  - Auto-stops immediately when status becomes `FT` (Full-Time) and auto-ingests final score,
    shots, and red cards into `football_analytics.db` to generate coaching recommendation cards.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
from typing import Any

import httpx

from database import DEFAULT_DB_PATH, get_connection
from ingest_indonesia import ACTIVE_IDN_SEASON_ID, LIGA1_API_FOOTBALL_ID
from match_ingestion import ingest_match_result

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
CONFIG_FILE = DATA_DIR / "featured_match_config.json"
LOCAL_KEY_FILE = BASE_DIR / ".api_football_key"

WIB_TZ = timezone(timedelta(hours=7))
API_FOOTBALL_BASE = "https://v3.football.api-sports.io"
POLL_TTL_SECONDS = 90
MAX_DAILY_REQUESTS = 95

# Mapping internal team_id -> keywords for matching API-Football team names (League 279)
TEAM_MATCH_KEYWORDS: dict[str, list[str]] = {
    "AREMA": ["arema"],
    "BALI": ["bali united", "bali"],
    "BHAYANGKARA": ["bhayangkara"],
    "BORNEO": ["borneo", "pusamania"],
    "DEWA": ["dewa united", "dewa"],
    "GARUDAYAKSA": ["garudayaksa"],
    "ISENMULANG": ["isenmulang", "kalteng", "adhyaksa"],
    "JAVA": ["java united", "malut"],
    "MADURA": ["madura"],
    "PERSEBAYA": ["persebaya"],
    "PERSIB": ["persib"],
    "PERSIJA": ["persija"],
    "PERSIJAP": ["persijap"],
    "PERSIK": ["persik kediri", "persik"],
    "PERSITA": ["persita"],
    "PSIM": ["psim"],
    "PSM": ["psm makassar", "psm"],
    "PSS": ["pss sleman", "pss"],
}


def get_api_football_key() -> str | None:
    """Read API_FOOTBALL_KEY from environment or local private key file."""
    env_key = os.getenv("API_FOOTBALL_KEY", "").strip()
    if env_key:
        return env_key
    if LOCAL_KEY_FILE.exists():
        saved = LOCAL_KEY_FILE.read_text(encoding="utf-8").strip()
        if saved:
            return saved
    return None


def save_api_football_key(api_key: str) -> str:
    """Persist user's personal API-Football key locally with restricted permissions (0600)."""
    cleaned = api_key.strip()
    if len(cleaned) < 10:
        raise ValueError("API Key terlalu pendek. Pastikan Anda menyalin seluruh key dari dashboard.api-football.com.")
    LOCAL_KEY_FILE.write_text(cleaned, encoding="utf-8")
    try:
        os.chmod(LOCAL_KEY_FILE, 0o600)
    except OSError:
        pass
    return f"{cleaned[:4]}••••{cleaned[-4:]}"


def clear_api_football_key() -> None:
    if LOCAL_KEY_FILE.exists():
        LOCAL_KEY_FILE.unlink()


def mask_key(api_key: str | None) -> str | None:
    if not api_key or len(api_key) < 8:
        return None
    return f"{api_key[:4]}••••{api_key[-4:]}"


def _default_config(db_name: str = DEFAULT_DB_PATH) -> dict[str, Any]:
    """Pick the next marquee scheduled BRI Super League match as default Featured Match."""
    featured_id = None
    conn = get_connection(db_name)
    try:
        # Prefer marquee fixtures like Persita vs Persib, Arema vs Persebaya, Persija, Persib, Bali
        rows = conn.execute(
            """
            SELECT match_id, home_team_id, away_team_id, match_date, matchday
            FROM matches
            WHERE season_id = ? AND status = 'SCHEDULED'
            ORDER BY match_date ASC
            LIMIT 12
            """,
            (ACTIVE_IDN_SEASON_ID,),
        ).fetchall()
        preferred = {"PERSITA", "PERSIB", "AREMA", "PERSEBAYA", "PERSIJA", "BALI"}
        for r in rows:
            if r["home_team_id"] in preferred and r["away_team_id"] in preferred:
                featured_id = r["match_id"]
                break
        if not featured_id and rows:
            featured_id = rows[0]["match_id"]
    finally:
        conn.close()

    return {
        "featured_match_id": featured_id,
        "api_football_fixture_id": None,
        "auto_enabled": True,
        "poll_interval_seconds": POLL_TTL_SECONDS,
        "daily_budget": {
            "date_wib": datetime.now(WIB_TZ).strftime("%Y-%m-%d"),
            "requests_used": 0,
            "max_requests": MAX_DAILY_REQUESTS,
        },
        "last_poll_at": None,
        "last_upstream_status": "IDLE",
        "last_live_snapshot": None,
        "auto_ingested_match_ids": [],
    }


def load_featured_config(db_name: str = DEFAULT_DB_PATH) -> dict[str, Any]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if CONFIG_FILE.exists():
        try:
            cfg = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            today_wib = datetime.now(WIB_TZ).strftime("%Y-%m-%d")
            if cfg.get("daily_budget", {}).get("date_wib") != today_wib:
                cfg["daily_budget"] = {
                    "date_wib": today_wib,
                    "requests_used": 0,
                    "max_requests": MAX_DAILY_REQUESTS,
                }
                save_featured_config(cfg)
            return cfg
        except Exception:
            pass
    cfg = _default_config(db_name)
    save_featured_config(cfg)
    return cfg


def save_featured_config(cfg: dict[str, Any]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")


def set_featured_match(
    match_id: str,
    api_football_fixture_id: int | None = None,
    auto_enabled: bool = True,
    db_name: str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Select the single weekly Featured Match to auto-track."""
    conn = get_connection(db_name)
    try:
        row = conn.execute(
            "SELECT match_id, home_team_id, away_team_id, matchday, match_date, status FROM matches WHERE match_id = ?",
            (match_id,),
        ).fetchone()
        if not row:
            raise KeyError(f"Pertandingan '{match_id}' tidak ditemukan di jadwal ILeague.")
    finally:
        conn.close()

    cfg = load_featured_config(db_name)
    changed = cfg.get("featured_match_id") != match_id
    cfg["featured_match_id"] = match_id
    cfg["auto_enabled"] = bool(auto_enabled)
    if api_football_fixture_id is not None:
        cfg["api_football_fixture_id"] = int(api_football_fixture_id)
    elif changed:
        cfg["api_football_fixture_id"] = None
        cfg["last_live_snapshot"] = None
        cfg["last_poll_at"] = None
        cfg["last_upstream_status"] = "IDLE"
    save_featured_config(cfg)
    return cfg


def _get_match_details(match_id: str | None, db_name: str = DEFAULT_DB_PATH) -> dict[str, Any] | None:
    if not match_id:
        return None
    conn = get_connection(db_name)
    try:
        row = conn.execute(
            """
            SELECT m.match_id, m.matchday, m.match_date, m.status, m.home_score, m.away_score,
                   ht.team_id AS home_team_id, ht.name AS home_team_name, ht.short_name AS home_team_short,
                   ht.stadium_name AS venue,
                   at.team_id AS away_team_id, at.name AS away_team_name, at.short_name AS away_team_short
            FROM matches m
            JOIN teams ht ON ht.team_id = m.home_team_id
            JOIN teams at ON at.team_id = m.away_team_id
            WHERE m.match_id = ?
            """,
            (match_id,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


API_FOOTBALL_LIGA1_ID = 274  # Exact API-Football League ID for Liga 1 / BRI Super League Indonesia


def _team_matches_name(team_id: str, api_name: str) -> bool:
    low = api_name.lower()
    for kw in TEAM_MATCH_KEYWORDS.get(team_id, [team_id.lower()]):
        if kw in low:
            return True
    return False


def _match_window_state(match_date_str: str, now_wib: datetime) -> tuple[str, int]:
    """
    Determine whether current WIB time is BEFORE, INSIDE, or AFTER the match polling window
    [kickoff - 10 min, kickoff + 150 min]. Returns (window_state, minutes_to_kickoff).
    """
    kickoff = datetime.strptime(match_date_str[:16], "%Y-%m-%d %H:%M").replace(tzinfo=WIB_TZ)
    mins_to_ko = int((kickoff - now_wib).total_seconds() // 60)
    if now_wib < kickoff - timedelta(minutes=10):
        return "BEFORE_WINDOW", mins_to_ko
    if now_wib <= kickoff + timedelta(minutes=150):
        return "ACTIVE_WINDOW", mins_to_ko
    return "AFTER_WINDOW", mins_to_ko


async def _api_football_get(path: str, params: dict[str, Any], api_key: str, cfg: dict[str, Any]) -> dict[str, Any]:
    budget = cfg["daily_budget"]
    if budget["requests_used"] >= budget["max_requests"]:
        raise RuntimeError(
            f"Batas pengaman harian ({budget['max_requests']} req/hari) tercapai agar kuota gratis 100 req/hari tetap aman."
        )
    async with httpx.AsyncClient(timeout=12.0) as client:
        resp = await client.get(
            f"{API_FOOTBALL_BASE}{path}",
            params=params,
            headers={"x-apisports-key": api_key},
        )
        resp.raise_for_status()
        budget["requests_used"] += 1
        data = resp.json()
        if data.get("errors"):
            errs = data["errors"]
            err_msg = str(errs) if not isinstance(errs, dict) else "; ".join(f"{k}: {v}" for k, v in errs.items())
            raise RuntimeError(f"API-Football error: {err_msg}")
        return data


async def poll_featured_match(
    dc_model,
    force_poll: bool = False,
    db_name: str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """
    Evaluate and (when inside active match window + 90s TTL expired) poll ONLY the single
    weekly Featured Match from API-Football (League 274 = Liga 1 Indonesia).
    Uses Free-Plan-compatible `/fixtures?league=274&live=all` to auto-discover the fixture_id
    once kickoff starts, then `/fixtures?id=<fixture_id>` every 90s until `FT` (auto-stop + auto-ingest).
    """
    cfg = load_featured_config(db_name)
    match = _get_match_details(cfg.get("featured_match_id"), db_name)
    api_key = get_api_football_key()
    now_wib = datetime.now(WIB_TZ)
    now_utc = datetime.now(timezone.utc)

    if not match:
        return {
            "configured": bool(api_key),
            "api_key_masked": mask_key(api_key),
            "featured_match": None,
            "state": "NO_MATCH_SELECTED",
            "message": "Belum ada laga pilihan pekan ini.",
            "daily_budget": cfg["daily_budget"],
        }

    h_id = match["home_team_id"]
    a_id = match["away_team_id"]
    pre = dc_model.predict_match_probabilities(h_id, a_id)
    window_state, mins_to_ko = _match_window_state(match["match_date"], now_wib)

    already_ft = match["status"] == "FINISHED" or (
        cfg.get("last_live_snapshot", {}) or {}
    ).get("status_short") in {"FT", "AET", "PEN"}

    ttl_remaining = 0
    if cfg.get("last_poll_at"):
        try:
            last_dt = datetime.fromisoformat(cfg["last_poll_at"])
            elapsed = (now_utc - last_dt).total_seconds()
            ttl_remaining = max(0, int(POLL_TTL_SECONDS - elapsed))
        except Exception:
            ttl_remaining = 0

    should_poll = False
    poll_reason = "STANDBY"
    if not api_key:
        poll_reason = "NO_API_KEY"
    elif not cfg.get("auto_enabled", True) and not force_poll:
        poll_reason = "AUTO_PAUSED"
    elif already_ft:
        poll_reason = "COMPLETED_AUTO_STOPPED"
    elif ttl_remaining > 0:
        poll_reason = f"CACHED_TTL_{ttl_remaining}S"
    elif window_state == "ACTIVE_WINDOW" or force_poll:
        should_poll = True
        poll_reason = "POLLING_UPSTREAM"
    elif window_state == "BEFORE_WINDOW":
        poll_reason = "SLEEPING_BEFORE_KICKOFF"
    else:
        poll_reason = "AFTER_MATCH_WINDOW"

    poll_error = None
    auto_ingested = False

    if should_poll and api_key:
        try:
            fx_id = cfg.get("api_football_fixture_id")
            live_item = None

            # Step A: Resolve fixture_id via Free-Plan-allowed `/fixtures?league=274&live=all`
            if not fx_id:
                data = await _api_football_get(
                    "/fixtures",
                    {"league": API_FOOTBALL_LIGA1_ID, "live": "all"},
                    api_key,
                    cfg,
                )
                for item in data.get("response", []):
                    h_name = item.get("teams", {}).get("home", {}).get("name", "")
                    a_name = item.get("teams", {}).get("away", {}).get("name", "")
                    if _team_matches_name(h_id, h_name) and _team_matches_name(a_id, a_name):
                        fx_id = int(item["fixture"]["id"])
                        cfg["api_football_fixture_id"] = fx_id
                        live_item = item
                        break
            else:
                # Step B: Poll single fixture by ID (1 req/90s, works in-play & at FT on Free Plan!)
                data = await _api_football_get("/fixtures", {"id": fx_id}, api_key, cfg)
                resp_list = data.get("response", [])
                live_item = resp_list[0] if resp_list else None

            cfg["last_poll_at"] = now_utc.isoformat()
            if live_item:
                fx = live_item.get("fixture", {})
                st = fx.get("status", {})
                goals = live_item.get("goals", {})
                events_raw = live_item.get("events", []) or []

                h_goals = int(goals.get("home") or 0)
                a_goals = int(goals.get("away") or 0)
                minute = int(st.get("elapsed") or 0)
                st_short = str(st.get("short") or "NS").upper()

                # Count red cards from live events
                h_red = 0
                a_red = 0
                parsed_events = []
                api_h_id = live_item.get("teams", {}).get("home", {}).get("id")
                for ev in events_raw:
                    ev_type = str(ev.get("type") or "")
                    ev_detail = str(ev.get("detail") or "")
                    ev_min = int((ev.get("time") or {}).get("elapsed") or 0)
                    ev_team_id = (ev.get("team") or {}).get("id")
                    is_home_ev = ev_team_id == api_h_id
                    if ev_type == "Card" and "Red" in ev_detail:
                        if is_home_ev:
                            h_red += 1
                        else:
                            a_red += 1
                    if ev_type in ("Goal", "Card"):
                        parsed_events.append(
                            {
                                "minute": ev_min,
                                "team": match["home_team_short"] if is_home_ev else match["away_team_short"],
                                "type": ev_type.upper(),
                                "detail": f"{ev_detail} — {(ev.get('player') or {}).get('name', '')}".strip(" —"),
                            }
                        )

                cfg["last_live_snapshot"] = {
                    "fixture_id": fx_id,
                    "status_short": st_short,
                    "status_long": st.get("long") or st_short,
                    "minute": minute,
                    "home_goals": h_goals,
                    "away_goals": a_goals,
                    "home_red": h_red,
                    "away_red": a_red,
                    "events": parsed_events[-12:],
                    "fetched_at_wib": now_wib.strftime("%Y-%m-%d %H:%M:%S WIB"),
                }
                cfg["last_upstream_status"] = st_short

                # Auto-stop & Auto-ingest when FT is reached!
                if st_short in {"FT", "AET", "PEN"} and match["match_id"] not in cfg.get("auto_ingested_match_ids", []):
                    payload_ing = {
                        "match_id": match["match_id"],
                        "matchday": match["matchday"],
                        "match_date": match["match_date"],
                        "home_team_id": h_id,
                        "away_team_id": a_id,
                        "home_score": h_goals,
                        "away_score": a_goals,
                    }
                    if h_red > 0 or a_red > 0:
                        payload_ing["anomaly_type"] = "RED_CARD_IMPACT"
                        payload_ing["affected_team_id"] = h_id if h_red >= a_red else a_id
                        payload_ing["tactical_explanation"] = (
                            f"Auto-Tracker API-Football: terjadi kartu merah ({match['home_team_short']} {h_red} RC, "
                            f"{match['away_team_short']} {a_red} RC) pada laga resmi Pekan {match['matchday']}."
                        )
                    ingest_match_result(payload_ing, db_name=db_name, recalculate_model=True)
                    cfg.setdefault("auto_ingested_match_ids", []).append(match["match_id"])
                    auto_ingested = True
                    poll_reason = "FT_AUTO_INGESTED"
            else:
                cfg["last_upstream_status"] = "FIXTURE_NOT_FOUND_YET"
                poll_error = (
                    f"Laga {match['home_team_name']} vs {match['away_team_name']} ({date_iso}) "
                    "belum ditemukan di API-Football League 279 untuk tanggal tersebut (cek atau isi fixture_id manual)."
                )
            save_featured_config(cfg)
        except Exception as exc:
            poll_error = str(exc)
            cfg["last_poll_at"] = now_utc.isoformat()
            cfg["last_upstream_status"] = "ERROR"
            save_featured_config(cfg)

    # Compute In-Play probabilities from latest snapshot (or pre-match if not started yet)
    snap = cfg.get("last_live_snapshot")
    if snap and snap.get("status_short") not in {"NS", "TBD", "PST"}:
        minute = min(90, max(0, int(snap.get("minute") or 0)))
        if snap.get("status_short") in {"FT", "AET", "PEN"}:
            minute = 90
        hg = int(snap.get("home_goals") or 0)
        ag = int(snap.get("away_goals") or 0)
        h_red = int(snap.get("home_red") or 0)
        a_red = int(snap.get("away_red") or 0)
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
            h_mult = (0.72 ** h_red) * (1.25 ** a_red)
            a_mult = (0.72 ** a_red) * (1.25 ** h_red)
            r_lam = max(0.01, pre["expected_home_goals"] * rem_frac * h_mult)
            r_mu = max(0.01, pre["expected_away_goals"] * rem_frac * a_mult)
            r_rho = pre["score_dependence_rho"] * rem_frac
            mat = dc_model._build_score_matrix(r_lam, r_mu, r_rho, max_goals=8)
            hw = dr = aw = 0.0
            for dh in range(mat.shape[0]):
                for da in range(mat.shape[1]):
                    p = float(mat[dh, da])
                    if hg + dh > ag + da:
                        hw += p
                    elif hg + dh == ag + da:
                        dr += p
                    else:
                        aw += p
            in_play = {
                "prob_home_win": round(hw, 4),
                "prob_draw": round(dr, 4),
                "prob_away_win": round(aw, 4),
                "remaining_expected_home_goals": round(r_lam, 3),
                "remaining_expected_away_goals": round(r_mu, 3),
            }
    else:
        in_play = {
            "prob_home_win": pre["prob_home_win"],
            "prob_draw": pre["prob_draw"],
            "prob_away_win": pre["prob_away_win"],
            "remaining_expected_home_goals": pre["expected_home_goals"],
            "remaining_expected_away_goals": pre["expected_away_goals"],
        }

    return {
        "configured": bool(api_key),
        "api_key_masked": mask_key(api_key),
        "auto_enabled": bool(cfg.get("auto_enabled", True)),
        "poll_interval_seconds": POLL_TTL_SECONDS,
        "ttl_remaining_seconds": ttl_remaining,
        "window_state": window_state,
        "minutes_to_kickoff": mins_to_ko,
        "poll_reason": poll_reason,
        "poll_error": poll_error,
        "auto_ingested": auto_ingested,
        "api_football_fixture_id": cfg.get("api_football_fixture_id"),
        "daily_budget": cfg["daily_budget"],
        "featured_match": match,
        "live_snapshot": snap,
        "pre_match": {
            "prob_home_win": pre["prob_home_win"],
            "prob_draw": pre["prob_draw"],
            "prob_away_win": pre["prob_away_win"],
            "expected_home_goals": pre["expected_home_goals"],
            "expected_away_goals": pre["expected_away_goals"],
        },
        "in_play": in_play,
    }
