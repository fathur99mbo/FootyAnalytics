"""
Data Connectors & Cross-Provider Entity Resolution for FootyAnalytics.
Includes:
  1. APIFootballConnector with local 60s TTL cache (httpx async)
  2. SoccerDataConnector wrapping `soccerdata` (FBref / Understat / ClubElo)
  3. EntityResolver for Reep Register / Transfermarkt / FBref / API-Football IDs
"""

from __future__ import annotations

import os
import time
from typing import Any

import httpx

from database import DEFAULT_DB_PATH, get_connection


class TTLCache:
    """Lightweight in-memory TTL cache to respect free-tier API rate limits."""

    def __init__(self, ttl_seconds: int = 60):
        self.ttl_seconds = ttl_seconds
        self._store: dict[str, tuple[float, Any]] = {}
        self.hits = 0
        self.misses = 0

    def get(self, key: str) -> Any | None:
        entry = self._store.get(key)
        if not entry:
            self.misses += 1
            return None
        expires_at, value = entry
        if time.monotonic() > expires_at:
            self._store.pop(key, None)
            self.misses += 1
            return None
        self.hits += 1
        return value

    def set(self, key: str, value: Any) -> None:
        self._store[key] = (time.monotonic() + self.ttl_seconds, value)

    def stats(self) -> dict[str, Any]:
        now = time.monotonic()
        active_keys = [k for k, (exp, _) in self._store.items() if exp > now]
        return {
            "ttl_seconds": self.ttl_seconds,
            "active_entries": len(active_keys),
            "hits": self.hits,
            "misses": self.misses,
        }


class APIFootballConnector:
    """
    Async connector for API-Football v3 (https://v3.football.api-sports.io)
    with a 60-second local TTL cache. Falls back cleanly to local SQLite
    fixtures when API_FOOTBALL_KEY is not configured.
    """

    BASE_URL = "https://v3.football.api-sports.io"

    def __init__(self, api_key: str | None = None, ttl_seconds: int = 60):
        self.api_key = api_key or os.getenv("API_FOOTBALL_KEY")
        self.cache = TTLCache(ttl_seconds=ttl_seconds)

    @property
    def is_live_configured(self) -> bool:
        return bool(self.api_key)

    async def fetch_live_fixtures(self, league_id: int = 39) -> dict[str, Any]:
        cache_key = f"live_fixtures:{league_id}"
        cached = self.cache.get(cache_key)
        if cached is not None:
            return {"source": "cache", "cached": True, "data": cached}

        if not self.api_key:
            # Graceful fallback to local SQLite live/scheduled fixtures
            conn = get_connection()
            try:
                rows = conn.execute(
                    """
                    SELECT m.match_id, m.match_date, m.status, m.home_score, m.away_score,
                           ht.name AS home_team, at.name AS away_team
                    FROM matches m
                    JOIN teams ht ON ht.team_id = m.home_team_id
                    JOIN teams at ON at.team_id = m.away_team_id
                    WHERE m.status IN ('LIVE', 'SCHEDULED')
                    ORDER BY m.match_date ASC
                    LIMIT 10
                    """
                ).fetchall()
                payload = [dict(r) for r in rows]
            finally:
                conn.close()
            self.cache.set(cache_key, payload)
            return {
                "source": "local_fallback",
                "cached": False,
                "note": "Set API_FOOTBALL_KEY to query live API-Football endpoints.",
                "data": payload,
            }

        headers = {"x-apisports-key": self.api_key}
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{self.BASE_URL}/fixtures",
                params={"league": league_id, "live": "all"},
                headers=headers,
            )
            resp.raise_for_status()
            data = resp.json().get("response", [])
            self.cache.set(cache_key, data)
            return {"source": "api-football", "cached": False, "data": data}


class SoccerDataConnector:
    """
    Open-data interface wrapping `soccerdata` (FBref, Understat, ClubElo).
    Provides lazy optional import so the platform runs cleanly with zero
    runtime errors even in offline or minimal environments.
    """

    def __init__(self, league: str = "ENG-Premier League", season: str = "2025-2026"):
        self.league = league
        self.season = season
        self._available = self._check_package()

    @staticmethod
    def _check_package() -> bool:
        try:
            import importlib.util

            return importlib.util.find_spec("soccerdata") is not None
        except Exception:
            return False

    def status(self) -> dict[str, Any]:
        return {
            "provider": "soccerdata (FBref / Understat / ClubElo)",
            "package_installed": self._available,
            "configured_league": self.league,
            "configured_season": self.season,
            "mode": "live_scraper" if self._available else "seeded_local_mirror",
        }

    def fetch_club_elo(self) -> list[dict[str, Any]]:
        """Fetch latest ClubElo ratings via soccerdata or fall back to local DB."""
        if self._available:
            try:
                import soccerdata as sd  # type: ignore

                elo = sd.ClubElo()
                df = elo.read_by_date().reset_index()
                return df.head(20).to_dict(orient="records")
            except Exception:
                pass

        conn = get_connection()
        try:
            rows = conn.execute(
                "SELECT team_id, name, current_elo FROM teams ORDER BY current_elo DESC"
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


class EntityResolver:
    """
    Cross-provider entity ID resolution backed by `entity_id_mapping`
    (The Reep Register / Wikidata, Transfermarkt, FBref, Understat, API-Football).
    """

    def __init__(self, db_name: str = DEFAULT_DB_PATH):
        self.db_name = db_name

    def resolve(self, identifier: str) -> dict[str, Any] | None:
        conn = get_connection(self.db_name)
        try:
            row = conn.execute(
                """
                SELECT * FROM entity_id_mapping
                WHERE internal_id = ?
                   OR reep_wikidata_id = ?
                   OR transfermarkt_id = ?
                   OR fbref_id = ?
                   OR understat_id = ?
                   OR api_football_id = ?
                LIMIT 1
                """,
                (identifier, identifier, identifier, identifier, identifier, identifier),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def get_map_for_type(self, entity_type: str) -> dict[str, dict[str, Any]]:
        conn = get_connection(self.db_name)
        try:
            rows = conn.execute(
                "SELECT * FROM entity_id_mapping WHERE entity_type = ?",
                (entity_type,),
            ).fetchall()
            return {r["internal_id"]: dict(r) for r in rows}
        finally:
            conn.close()
