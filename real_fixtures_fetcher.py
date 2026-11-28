"""
Official ILeague (`ileague.id`) Schedule & Results Fetcher for BRI Super League 2026/27.

Fetches officially completed match results (Matchweeks 1-11+) and upcoming scheduled fixtures
(Matchweeks 11-14+) directly from the public ILeague portal:
  `https://www.ileague.id/fixtures/index/BRI_SUPER_LEAGUE_2026-27/{week}`

Normalizes all 18 BRI Super League clubs to canonical internal `team_id` values and caches
the real snapshot locally at `data/bri_super_league_2026_27_fixtures.json`.
Note: By design, production app ingestion only records official `FINISHED` results and
`SCHEDULED` fixtures (no live-score ticker in the finished application).
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
import html as htmllib
import json
from pathlib import Path
import re
from typing import Any

import httpx

BASE_DIR = Path(__file__).resolve().parent
CACHE_DIR = BASE_DIR / "data"
CACHE_FILE = CACHE_DIR / "bri_super_league_2026_27_fixtures.json"

ILEAGUE_BASE_URL = "https://www.ileague.id/fixtures/index/BRI_SUPER_LEAGUE_2026-27"
WIB_TZ = timezone(timedelta(hours=7))

# Canonical mapping from official ILeague club names to internal team_id
TEAM_NAME_TO_ID: dict[str, str] = {
    "AREMA FC": "AREMA",
    "AREMA": "AREMA",
    "BALI UNITED FC": "BALI",
    "BALI UNITED": "BALI",
    "BHAYANGKARA LAMPUNG FC": "BHAYANGKARA",
    "BHAYANGKARA PRESISI LAMPUNG FC": "BHAYANGKARA",
    "BHAYANGKARA PRESISI FC": "BHAYANGKARA",
    "BHAYANGKARA FC": "BHAYANGKARA",
    "BORNEO FC SAMARINDA": "BORNEO",
    "BORNEO FC": "BORNEO",
    "DEWA UNITED BANTEN FC": "DEWA",
    "DEWA UNITED FC": "DEWA",
    "DEWA UNITED": "DEWA",
    "GARUDAYAKSA FC": "GARUDAYAKSA",
    "GARUDAYAKSA": "GARUDAYAKSA",
    "ISENMULANG KALTENG FC": "ISENMULANG",
    "ISENMULANG FC": "ISENMULANG",
    "JAVA UNITED FC": "JAVA",
    "JAVA UNITED": "JAVA",
    "MADURA UNITED FC": "MADURA",
    "MADURA UNITED": "MADURA",
    "PERSEBAYA SURABAYA": "PERSEBAYA",
    "PERSEBAYA": "PERSEBAYA",
    "PERSIB BANDUNG": "PERSIB",
    "PERSIB": "PERSIB",
    "PERSIJA JAKARTA": "PERSIJA",
    "PERSIJA": "PERSIJA",
    "PERSIJAP JEPARA": "PERSIJAP",
    "PERSIJAP": "PERSIJAP",
    "PERSIK KEDIRI": "PERSIK",
    "PERSIK": "PERSIK",
    "PERSITA": "PERSITA",
    "PERSITA TANGERANG": "PERSITA",
    "PSIM YOGYAKARTA": "PSIM",
    "PSIM": "PSIM",
    "PSM MAKASSAR": "PSM",
    "PSM": "PSM",
    "PSS SLEMAN": "PSS",
    "PSS": "PSS",
}


def normalize_team_id(raw_name: str) -> str | None:
    cleaned = re.sub(r"\s+", " ", raw_name).strip().upper()
    if cleaned in TEAM_NAME_TO_ID:
        return TEAM_NAME_TO_ID[cleaned]
    for key, tid in TEAM_NAME_TO_ID.items():
        if key in cleaned or cleaned in key:
            return tid
    return None


def _parse_week_html(week: int, body: str, now_wib: datetime) -> list[dict[str, Any]]:
    """Parse all fixture/result rows from a single official ILeague matchweek page."""
    matches: list[dict[str, Any]] = []
    blocks = re.findall(
        r'<a[^>]*class="table-row"[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
        body,
        re.S,
    )
    for href, inner in blocks:
        bolds = [
            htmllib.unescape(re.sub(r"<[^>]+>", "", b)).strip()
            for b in re.findall(r"<b>(.*?)</b>", inner, re.S)
        ]
        if len(bolds) < 2:
            continue

        home_raw, away_raw = bolds[0], bolds[1]
        home_id = normalize_team_id(home_raw)
        away_id = normalize_team_id(away_raw)
        if not home_id or not away_id or home_id == away_id:
            continue

        date_m = re.search(r"/(\d{4}-\d{2}-\d{2})/", href)
        date_str = date_m.group(1) if date_m else now_wib.strftime("%Y-%m-%d")

        badge_m = re.search(
            r'<span[^>]*class="badge[^"]*"[^>]*>(.*?)</span>\s*</td>',
            inner,
            re.S,
        )
        badge_txt = (
            re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", badge_m.group(1)))).strip()
            if badge_m
            else ""
        )

        tds = re.findall(r"<td[^>]*>(.*?)</td>", inner, re.S)
        venue = htmllib.unescape(re.sub(r"<[^>]+>", "", tds[5])).strip() if len(tds) > 5 else ""
        venue = re.sub(r"\s+", " ", venue)

        status = "SCHEDULED"
        home_score: int | None = None
        away_score: int | None = None
        kickoff_time = "19:00"

        ft_match = re.search(r"\bFT\b.*?(\d+)\s*:\s*(\d+)", badge_txt, re.I)
        time_match = re.fullmatch(r"(\d{2}:\d{2})", badge_txt)
        plain_score = re.fullmatch(r"(\d+)\s*:\s*(\d+)", badge_txt)

        if ft_match:
            status = "FINISHED"
            home_score = int(ft_match.group(1))
            away_score = int(ft_match.group(2))
            kickoff_time = "19:00"
        elif time_match:
            kickoff_time = time_match.group(1)
            status = "SCHEDULED"
        elif plain_score:
            a_val, b_val = int(plain_score.group(1)), int(plain_score.group(2))
            if a_val >= 12 and b_val in (0, 15, 30, 45):
                kickoff_time = f"{a_val:02d}:{b_val:02d}"
                status = "SCHEDULED"
            else:
                status = "FINISHED"
                home_score = a_val
                away_score = b_val

        match_id = f"IDN_SL26_W{week:02d}_{home_id}_{away_id}"
        match_date = f"{date_str} {kickoff_time}:00"

        matches.append(
            {
                "match_id": match_id,
                "matchday": week,
                "match_date": match_date,
                "kickoff_wib": kickoff_time,
                "home_team_id": home_id,
                "away_team_id": away_id,
                "home_team_raw": home_raw,
                "away_team_raw": away_raw,
                "home_score": home_score,
                "away_score": away_score,
                "status": status,
                "venue": venue,
                "source_url": href,
                "badge_raw": badge_txt,
            }
        )
    return matches


def _fetch_single_week(week: int, now_wib: datetime) -> tuple[int, list[dict[str, Any]]]:
    url = f"{ILEAGUE_BASE_URL}/{week}"
    with httpx.Client(
        headers={"User-Agent": "FootyAnalyticsIndonesia/2.3 (+https://www.ileague.id)"},
        timeout=15.0,
        follow_redirects=True,
    ) as client:
        resp = client.get(url)
        resp.raise_for_status()
        return week, _parse_week_html(week, resp.text, now_wib)


def fetch_live_bri_super_league(
    start_week: int = 1,
    end_week: int = 14,
    save_cache: bool = True,
) -> dict[str, Any]:
    """
    Fetch official BRI Super League 2026/27 completed results and upcoming schedule
    directly from `https://www.ileague.id/fixtures/index/BRI_SUPER_LEAGUE_2026-27/{week}`.
    """
    now_wib = datetime.now(WIB_TZ)
    all_matches: list[dict[str, Any]] = []
    errors: list[str] = []

    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = {
            pool.submit(_fetch_single_week, wk, now_wib): wk
            for wk in range(start_week, end_week + 1)
        }
        week_results: dict[int, list[dict[str, Any]]] = {}
        for fut in as_completed(futures):
            wk = futures[fut]
            try:
                _, wk_matches = fut.result()
                week_results[wk] = wk_matches
            except Exception as exc:  # pragma: no cover - network resilience
                errors.append(f"week {wk}: {exc}")

    seen_ids: set[str] = set()
    for wk in sorted(week_results.keys()):
        for m in week_results[wk]:
            if m["match_id"] not in seen_ids:
                seen_ids.add(m["match_id"])
                all_matches.append(m)

    if not all_matches:
        raise RuntimeError(f"Failed to fetch any matches from ileague.id ({'; '.join(errors)})")

    finished_cnt = sum(1 for m in all_matches if m["status"] == "FINISHED")
    scheduled_cnt = sum(1 for m in all_matches if m["status"] == "SCHEDULED")

    payload = {
        "source": "ILeague Official Portal (ileague.id)",
        "source_url": ILEAGUE_BASE_URL,
        "competition": "BRI Super League 2026/27",
        "season_id": "IDN_L1_2026_27",
        "season_name": "2026/27",
        "weeks_fetched": [start_week, end_week],
        "synced_at": datetime.now(timezone.utc).isoformat(),
        "synced_at_wib": now_wib.strftime("%Y-%m-%d %H:%M WIB"),
        "total_matches": len(all_matches),
        "finished_count": finished_cnt,
        "live_count": 0,
        "scheduled_count": scheduled_cnt,
        "errors": errors,
        "matches": all_matches,
    }

    if save_cache:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        CACHE_FILE.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    return payload


def load_or_fetch_bri_super_league(
    force_refresh: bool = False,
    start_week: int = 1,
    end_week: int = 14,
) -> dict[str, Any]:
    """
    Return the cached official ILeague 2026/27 fixtures snapshot if available,
    or fetch fresh from `ileague.id` when `force_refresh=True` or cache is missing.
    """
    if not force_refresh and CACHE_FILE.exists():
        try:
            data = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
            if data.get("matches"):
                return data
        except Exception:
            pass

    try:
        return fetch_live_bri_super_league(start_week=start_week, end_week=end_week, save_cache=True)
    except Exception:
        if CACHE_FILE.exists():
            return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        raise


if __name__ == "__main__":
    data = fetch_live_bri_super_league(start_week=1, end_week=14, save_cache=True)
    print(
        f"Fetched {data['total_matches']} official ILeague BRI Super League 2026/27 matches: "
        f"{data['finished_count']} FINISHED, {data['scheduled_count']} SCHEDULED "
        f"(source: {data['source']}, synced {data['synced_at_wib']})"
    )
