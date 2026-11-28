"""Automated integration & unit test suite for FootyAnalytics."""

from fastapi.testclient import TestClient
import numpy as np
import pandas as pd

from dixon_coles import DixonColesModel
from main import app


def test_dixon_coles_probabilities_sum_to_one():
    rng = np.random.default_rng(7)
    teams = ["A", "B", "C", "D"]
    rows = []
    for _ in range(40):
        h, a = rng.choice(teams, size=2, replace=False)
        rows.append(
            {
                "home_team": str(h),
                "away_team": str(a),
                "home_goals": int(rng.poisson(1.5)),
                "away_goals": int(rng.poisson(1.1)),
                "days_ago": float(rng.uniform(0, 120)),
            }
        )
    model = DixonColesModel(xi=0.0019)
    params = model.fit(pd.DataFrame(rows))
    assert params["converged"]
    pred = model.predict_match_probabilities("A", "B")
    total = pred["prob_home_win"] + pred["prob_draw"] + pred["prob_away_win"]
    assert abs(total - 1.0) < 0.01
    assert pred["expected_home_goals"] > 0
    assert pred["expected_away_goals"] > 0


def test_rest_api_endpoints():
    with TestClient(app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["model"]["teams_fitted"] == 12

        matches = client.get("/api/matches?limit=12")
        assert matches.status_code == 200
        data = matches.json()
        assert data["count"] == 12
        first_id = data["matches"][0]["match_id"]

        pred = client.get(f"/api/predictions/{first_id}")
        assert pred.status_code == 200
        p = pred.json()["prediction"]
        assert abs(p["prob_home_win"] + p["prob_draw"] + p["prob_away_win"] - 1.0) < 0.01
        assert len(p["scoreline_matrix"]) == 5

        sim = client.post(
            "/api/predictions/simulate",
            json={"home_team_id": "ARS", "away_team_id": "MCI"},
        )
        assert sim.status_code == 200
        assert sim.json()["prediction"]["expected_home_goals"] > 0

        tactics = client.get("/api/teams/NFO/tactics")
        assert tactics.status_code == 200
        t_json = tactics.json()
        assert len(t_json["radar"]) == 6
        assert len(t_json["anomalies"]) >= 1

        scouting = client.get("/api/scouting/u23?max_age=23&position=MF")
        assert scouting.status_code == 200
        players = scouting.json()["players"]
        assert len(players) > 0
        assert all(pl["position"] == "MF" and pl["age"] <= 23.0 for pl in players)

        # Verify TTL cache hits on second call to connectors/status
        c1 = client.get("/api/connectors/status")
        c2 = client.get("/api/connectors/status")
        assert c1.status_code == 200 and c2.status_code == 200
        assert c2.json()["api_football"]["cache"]["hits"] >= 1

        # Cross-provider entity resolution (Reep / Transfermarkt)
        res = client.get("/api/connectors/resolve/Q114021923")
        assert res.status_code == 200
        assert res.json()["internal_id"] == "P001"


def test_websocket_live_match():
    with TestClient(app) as client:
        with client.websocket_connect("/ws/live-match") as ws:
            initial = ws.receive_json()
            assert initial["type"] == "match_tick"
            in_play = initial["probabilities"]["in_play"]
            assert abs(in_play["prob_home_win"] + in_play["prob_draw"] + in_play["prob_away_win"] - 1.0) < 0.01

            ws.send_json({"action": "toggle_pause"})
            paused = ws.receive_json()
            assert paused["paused"] is True

            ws.send_json({"action": "set_speed", "speed": 5})
            fast = ws.receive_json()
            assert fast["speed"] == 5


def test_indonesia_liga1_endpoints():
    with TestClient(app) as client:
        root = client.get("/")
        assert root.status_code == 200
        assert "FootyAnalytics Indonesia: BRI Super League" in root.text

        health = client.get("/api/health").json()
        idn_m = health["indonesia_model"]
        assert idn_m["teams_fitted"] == 18
        assert idn_m["diagnostics"]["tsg_priors_active"] is True
        assert len(idn_m["diagnostics"]["video_filtered_matches"]) >= 6
        assert len(idn_m["diagnostics"]["late_conceded_flagged_teams"]) >= 3

        matches = client.get("/api/indonesia/matches?limit=125").json()
        assert matches["count"] >= 100
        assert matches["schedule_summary"]["finished_count"] >= 90
        assert matches["schedule_summary"]["scheduled_count"] >= 25
        anomalies = [m for m in matches["matches"] if m["has_video_diagnostic"]]
        assert len(anomalies) >= 6

        sync_st = client.get("/api/indonesia/sync/status")
        assert sync_st.status_code == 200
        assert "ileague.id" in sync_st.json()["source"].lower()

        diag = client.get(f"/api/indonesia/matches/{anomalies[0]['match_id']}/diagnostic")
        assert diag.status_code == 200
        d_json = diag.json()
        assert d_json["video_diagnostic"]["has_anomaly"] is True
        assert "http" in d_json["video_diagnostic"]["video_highlight_url"]
        assert d_json["home_team"]["tsg_prior"] is not None

        u23 = client.get("/api/indonesia/scouting/u23").json()
        assert u23["count"] >= 18
        assert all(p["birth_date"] >= "2003-01-01" for p in u23["players"])
        assert u23["players"][0]["undervalued_score"] >= u23["players"][-1]["undervalued_score"]

        sim = client.post(
            "/api/indonesia/simulate",
            json={"home_team_id": "PERSITA", "away_team_id": "PERSIB"},
        )
        assert sim.status_code == 200
        p = sim.json()["prediction"]
        assert abs(p["prob_home_win"] + p["prob_draw"] + p["prob_away_win"] - 1.0) < 0.01


def test_tactical_engine_and_ingestion_endpoints():
    from tactical_engine import evaluate_match_diagnostics

    # Verify all 4 tactical rules fire as specified
    cards = evaluate_match_diagnostics(
        match_id="TEST_M1",
        team_id="PERSIJAP",
        team_name="Persijap Jepara",
        gf=0,
        ga=2,
        xg=1.9,             # xG - GF = 1.9 >= 1.0 -> FINISHING_EFFICIENCY
        xga=0.6,            # GA - xGA = 1.4 >= 1.0 & shots_conceded=4 <= 5 -> DEFENSIVE_LINE_DROP
        shots_conceded=4,
        ppda=17.5,          # PPDA > 16.0 & Field Tilt < 40 -> PRESSING_FATIGUE
        field_tilt=35.0,
        late_goal_conceded_pct=43.6,  # > 30% -> LATE_GOAL_VULNERABILITY
    )
    cats = {c["category"] for c in cards}
    assert {"FINISHING_EFFICIENCY", "DEFENSIVE_LINE_DROP", "PRESSING_FATIGUE", "LATE_GOAL_VULNERABILITY"}.issubset(cats)

    with TestClient(app) as client:
        # Travel distance tags on /api/indonesia/matches
        m_res = client.get("/api/indonesia/matches?matchday=11&limit=20").json()
        assert m_res["count"] >= 9
        assert "travel_distance_km" in m_res["matches"][0]
        assert "travel_tag" in m_res["matches"][0]

        # Post-match analysis endpoint with recommendation cards on real Pekan 11 Borneo 2-3 Persita
        a_res = client.get("/api/indonesia/matches/IDN_SL26_W11_BORNEO_PERSITA/analysis")
        assert a_res.status_code == 200
        a_json = a_res.json()
        assert a_json["divergence"] is not None
        assert len(a_json["tactical_cards"]) >= 2
        assert "http" in a_json["video_highlight_url"]

        # Opposition scouting & 6-interval late-goal vulnerability matrix
        opp = client.get("/api/indonesia/tactics/opposition/PERSIJAP")
        assert opp.status_code == 200
        o_json = opp.json()
        assert len(o_json["minute_intervals"]) == 6
        assert o_json["minute_intervals"][-1]["interval"] == "75-90'"
        assert o_json["benchmarks"]["late_vulnerability_alert"] is True

        # U-23 Scouting with max_age <= 23 & goal_contributions
        u23 = client.get("/api/indonesia/scouting/u23?max_age=23").json()
        assert u23["count"] > 0
        assert all(pl["age"] <= 23.0 and "goal_contributions" in pl for pl in u23["players"])

        # Automated result ingestion endpoint (test clean insert + rollback check)
        ing = client.post(
            "/api/indonesia/matches/ingest",
            json={
                "match_id": "IDN_SL26_W15_TEST_PSIM_PERSIJAP",
                "matchday": 15,
                "home_team_id": "PSIM",
                "away_team_id": "PERSIJAP",
                "home_score": 0,
                "away_score": 2,
                "home_xg": 1.85,
                "away_xg": 0.65,
                "home_shots": 15,
                "away_shots": 4,
                "home_ppda": 16.9,
                "home_field_tilt": 37.0,
            },
        )
        assert ing.status_code == 200
        ij = ing.json()
        assert ij["cards_generated"] >= 4
        assert ij["dixon_coles_update"]["converged"] is True


def test_manual_inplay_calculator_endpoint():
    with TestClient(app) as client:
        # 1. Minute 0 baseline
        r0 = client.post(
            "/api/indonesia/inplay-calc",
            json={"home_team_id": "PERSITA", "away_team_id": "PERSIB", "home_goals": 0, "away_goals": 0, "minute": 0},
        )
        assert r0.status_code == 200
        ip0 = r0.json()["in_play"]
        assert abs(ip0["prob_home_win"] + ip0["prob_draw"] + ip0["prob_away_win"] - 1.0) < 0.01

        # 2. Minute 60, Home leads 1-0 -> Home win probability must increase sharply
        r1 = client.post(
            "/api/indonesia/inplay-calc",
            json={"home_team_id": "PERSITA", "away_team_id": "PERSIB", "home_goals": 1, "away_goals": 0, "minute": 60},
        )
        assert r1.status_code == 200
        ip1 = r1.json()["in_play"]
        assert ip1["prob_home_win"] > ip0["prob_home_win"] + 0.15

        # 3. Same state with Home red card -> Home win probability drops vs 11v11
        r2 = client.post(
            "/api/indonesia/inplay-calc",
            json={
                "home_team_id": "PERSITA", "away_team_id": "PERSIB",
                "home_goals": 1, "away_goals": 0, "minute": 60, "home_red_cards": 1,
            },
        )
        assert r2.status_code == 200
        ip2 = r2.json()["in_play"]
        assert ip2["prob_home_win"] < ip1["prob_home_win"]
        assert abs(ip2["prob_home_win"] + ip2["prob_draw"] + ip2["prob_away_win"] - 1.0) < 0.01


def test_featured_weekly_match_auto_tracker():
    with TestClient(app) as client:
        st = client.get("/api/indonesia/featured-match/status")
        assert st.status_code == 200
        d = st.json()
        assert d["featured_match"] is not None
        assert d["poll_interval_seconds"] == 90
        assert d["daily_budget"]["max_requests"] == 95

        sel = client.post(
            "/api/indonesia/featured-match/select",
            json={"match_id": "IDN_SL26_W11_PERSITA_PERSIB", "auto_enabled": True},
        )
        assert sel.status_code == 200
        sj = sel.json()
        assert sj["featured_match"]["match_id"] == "IDN_SL26_W11_PERSITA_PERSIB"
        assert sj["pre_match"]["prob_home_win"] > 0


def test_pwa_android_endpoints():
    with TestClient(app) as client:
        # 1. Manifest endpoint
        mf = client.get("/manifest.webmanifest")
        assert mf.status_code == 200
        assert "application/manifest+json" in mf.headers.get("content-type", "")
        mf_json = mf.json()
        assert mf_json["display"] == "standalone"
        assert mf_json["short_name"] == "FootyIDN"
        assert len(mf_json["icons"]) >= 2

        # 2. Service Worker endpoint with root scope header
        sw = client.get("/sw.js")
        assert sw.status_code == 200
        assert "javascript" in sw.headers.get("content-type", "")
        assert sw.headers.get("service-worker-allowed") == "/"
        assert "APP_SHELL" in sw.text

        # 3. Static PNG icons
        for icon_path in ("/static/icons/icon-192.png", "/static/icons/icon-512.png", "/static/icons/icon-maskable-512.png"):
            ic = client.get(icon_path)
            assert ic.status_code == 200
            assert ic.headers.get("content-type") == "image/png"
            assert ic.content[:8] == b"\x89PNG\r\n\x1a\n"

        # 4. Root dashboard HTML includes manifest link, theme-color, install button, & SW registration
        root = client.get("/")
        assert root.status_code == 200
        assert 'rel="manifest" href="/manifest.webmanifest"' in root.text
        assert 'id="pwa-install-btn"' in root.text
        assert "navigator.serviceWorker.register('/sw.js'" in root.text






