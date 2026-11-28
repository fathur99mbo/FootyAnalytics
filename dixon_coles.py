"""
Hybrid Dixon-Coles Bivariate Poisson Predictive Engine with:
  1. Exponential time-decay weighting (xi)
  2. TSG PT LIB Bayesian Prior Integration (for small-sample clubs < 10 matches
     and >75th-percentile late-goal conceded defensive adjustments)
  3. Video Highlight Anomaly Calibration Filter (dampens match likelihood weight
     and shields team attack alpha when outcomes are driven by red cards,
     goalkeeper blunders, or deflections verified via match_video_adjustments)
"""

from __future__ import annotations

from typing import Any

import numpy as np
from scipy.optimize import minimize
from scipy.stats import poisson


class DixonColesModel:
    def __init__(self, xi: float = 0.0019):
        self.xi = xi  # Exponential time-decay rate
        self.teams: list[str] = []
        self.params: dict[str, Any] = {}

    @staticmethod
    def tau(x: int, y: int, lambda_param: float, mu_param: float, rho: float) -> float:
        if x == 0 and y == 0:
            return 1.0 - (lambda_param * mu_param * rho)
        elif x == 0 and y == 1:
            return 1.0 + (lambda_param * rho)
        elif x == 1 and y == 0:
            return 1.0 + (mu_param * rho)
        elif x == 1 and y == 1:
            return 1.0 - rho
        else:
            return 1.0

    @staticmethod
    def _tau_vectorized(
        x: np.ndarray,
        y: np.ndarray,
        lambda_val: np.ndarray,
        mu_val: np.ndarray,
        rho: float,
    ) -> np.ndarray:
        t = np.ones_like(lambda_val, dtype=float)
        m00 = (x == 0) & (y == 0)
        m01 = (x == 0) & (y == 1)
        m10 = (x == 1) & (y == 0)
        m11 = (x == 1) & (y == 1)
        t[m00] = 1.0 - (lambda_val[m00] * mu_val[m00] * rho)
        t[m01] = 1.0 + (lambda_val[m01] * rho)
        t[m10] = 1.0 + (mu_val[m10] * rho)
        t[m11] = 1.0 - rho
        return t

    def fit(
        self,
        matches_df,
        tsg_priors: dict[str, dict[str, Any]] | None = None,
        video_adjustments: dict[str, dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """
        Fit hybrid Dixon-Coles bivariate Poisson model.
        matches_df columns: home_team, away_team, home_goals, away_goals, days_ago,
                            optional match_id, home_xg, away_xg.
        tsg_priors: optional dict keyed by team_id with TSG PT LIB report priors.
        video_adjustments: optional dict keyed by match_id with video anomaly records.
        """
        if matches_df is None or len(matches_df) == 0:
            raise ValueError("matches_df cannot be empty.")

        priors = tsg_priors or {}
        v_adj = video_adjustments or {}

        team_set = set(matches_df["home_team"]).union(set(matches_df["away_team"]))
        team_set = team_set.union(set(priors.keys()))
        self.teams = sorted(list(team_set))
        n_teams = len(self.teams)
        team_map = {team: i for i, team in enumerate(self.teams)}

        h_idx = np.array([team_map[t] for t in matches_df["home_team"]], dtype=int)
        a_idx = np.array([team_map[t] for t in matches_df["away_team"]], dtype=int)
        x = matches_df["home_goals"].to_numpy(dtype=int)
        y = matches_df["away_goals"].to_numpy(dtype=int)

        if "days_ago" in matches_df.columns:
            t_diff = matches_df["days_ago"].fillna(0).to_numpy(dtype=float)
        else:
            t_diff = np.zeros(len(matches_df), dtype=float)
        weights = np.exp(-self.xi * np.maximum(t_diff, 0.0))

        # --- Video Highlight Anomaly Calibration Filter ---
        # Downweight matches driven by stochastic red cards / goalkeeper blunders / deflections
        # and shield the unlucky/affected club's attack alpha from over-penalization.
        video_filtered_matches: list[str] = []
        alpha_shield_boost = np.zeros(n_teams, dtype=float)
        if "match_id" in matches_df.columns and v_adj:
            match_ids = matches_df["match_id"].tolist()
            has_xg = "home_xg" in matches_df.columns and "away_xg" in matches_df.columns
            h_xg_arr = matches_df["home_xg"].fillna(1.2).to_numpy(dtype=float) if has_xg else None
            a_xg_arr = matches_df["away_xg"].fillna(1.0).to_numpy(dtype=float) if has_xg else None

            for row_i, mid in enumerate(match_ids):
                if mid not in v_adj:
                    continue
                adj = v_adj[mid]
                factor = float(np.clip(adj.get("xg_adjustment_factor", 0.6), 0.25, 1.0))
                weights[row_i] *= factor
                video_filtered_matches.append(mid)

                # If outcome deviated strongly from xG, shield affected team's attack alpha
                affected_tid = adj.get("affected_team_id")
                if affected_tid in team_map and has_xg:
                    idx_aff = team_map[affected_tid]
                    if h_idx[row_i] == idx_aff and (h_xg_arr[row_i] - x[row_i]) >= 0.8:
                        alpha_shield_boost[idx_aff] += min(0.08, (h_xg_arr[row_i] - x[row_i]) * 0.03)
                    elif a_idx[row_i] == idx_aff and (a_xg_arr[row_i] - y[row_i]) >= 0.8:
                        alpha_shield_boost[idx_aff] += min(0.08, (a_xg_arr[row_i] - y[row_i]) * 0.03)

        # --- TSG PT LIB Bayesian Priors ---
        team_match_counts = np.zeros(n_teams, dtype=int)
        for i in h_idx:
            team_match_counts[i] += 1
        for i in a_idx:
            team_match_counts[i] += 1

        prior_alpha = np.repeat(1.0, n_teams)
        prior_beta = np.repeat(-0.8, n_teams)
        prior_strength = np.repeat(0.005, n_teams)  # gentle L2 baseline
        prior_adjusted_teams: list[str] = []
        late_conceded_flagged_teams: list[str] = []

        gamma_prior = 0.25
        gamma_prior_weight = 0.0
        late_beta_bump = np.zeros(n_teams, dtype=float)

        if priors:
            home_adv_vals = [
                float(p["baseline_home_advantage"])
                for p in priors.values()
                if p.get("baseline_home_advantage") is not None
            ]
            if home_adv_vals:
                gamma_prior = float(np.mean(home_adv_vals))
                # Pull gamma smoothly into TSG PT LIB home-bias band (~0.35-0.45 in Liga 1)
                gamma_prior_weight = 6.0

            late_vals = [
                float(p["late_goal_conceded_pct"])
                for p in priors.values()
                if p.get("late_goal_conceded_pct") is not None
            ]
            p75_late = float(np.percentile(late_vals, 75)) if late_vals else 35.0

            for team, p in priors.items():
                if team not in team_map:
                    continue
                idx = team_map[team]
                prior_alpha[idx] = float(p.get("baseline_attack_prior", 1.0))
                prior_beta[idx] = float(p.get("baseline_defense_prior", -0.8))

                # Stronger Bayesian prior when historical sample in current season < 10 matches
                if team_match_counts[idx] < 10:
                    shortfall = (10 - team_match_counts[idx]) / 10.0
                    prior_strength[idx] = 0.35 + 1.4 * shortfall
                    prior_adjusted_teams.append(team)
                else:
                    prior_strength[idx] = 0.04

                # Adjust defense beta upward (more vulnerable) for teams >75th percentile late-conceded %
                late_pct = float(p.get("late_goal_conceded_pct", 0.0))
                if late_pct >= p75_late:
                    excess = (late_pct - p75_late) / 100.0
                    late_beta_bump[idx] = round(0.06 + min(0.08, excess * 0.6), 4)
                    late_conceded_flagged_teams.append(team)

        init_params = np.concatenate([
            prior_alpha,
            prior_beta,
            [gamma_prior],
            [-0.04],
        ])

        bounds = (
            [(-2.5, 4.0)] * n_teams
            + [(-4.0, 2.5)] * n_teams
            + [(-0.5, 1.2)]
            + [(-0.25, 0.25)]
        )

        def neg_log_likelihood(params: np.ndarray) -> float:
            alpha = params[:n_teams]
            beta = params[n_teams : 2 * n_teams]
            gamma = params[-2]
            rho = params[-1]

            lambda_val = np.exp(np.clip(alpha[h_idx] + beta[a_idx] + gamma, -4.0, 3.0))
            mu_val = np.exp(np.clip(alpha[a_idx] + beta[h_idx], -4.0, 3.0))

            tau_vals = self._tau_vectorized(x, y, lambda_val, mu_val, rho)
            if np.any(tau_vals <= 1e-9):
                return 1e9

            log_p = (
                np.log(tau_vals)
                + poisson.logpmf(x, lambda_val)
                + poisson.logpmf(y, mu_val)
            )
            prior_pen = float(
                np.sum(prior_strength * ((alpha - prior_alpha) ** 2 + (beta - prior_beta) ** 2))
                + gamma_prior_weight * ((gamma - gamma_prior) ** 2)
                + 2.0 * ((rho + 0.05) ** 2)
            )
            return float(-np.sum(weights * log_p) + prior_pen)

        # Identifiability constraint: sum of attack strengths = n_teams
        constraints = [{"type": "eq", "fun": lambda p: np.sum(p[:n_teams]) - n_teams}]
        opt_res = minimize(
            neg_log_likelihood,
            init_params,
            constraints=constraints,
            bounds=bounds,
            method="SLSQP",
            options={"maxiter": 300, "ftol": 1e-6},
        )

        raw_alpha = opt_res.x[:n_teams] + alpha_shield_boost
        # Re-center alpha to preserve identifiability sum = n_teams
        raw_alpha = raw_alpha - (np.mean(raw_alpha) - 1.0)
        raw_beta = opt_res.x[n_teams : 2 * n_teams] + late_beta_bump

        self.params = {
            "alpha": {team: float(raw_alpha[team_map[team]]) for team in self.teams},
            "beta": {team: float(raw_beta[team_map[team]]) for team in self.teams},
            "gamma": float(opt_res.x[-2]),
            "rho": float(opt_res.x[-1]),
            "converged": bool(opt_res.success),
            "n_matches": int(len(matches_df)),
            "diagnostics": {
                "tsg_priors_active": bool(priors),
                "prior_adjusted_teams": sorted(prior_adjusted_teams),
                "late_conceded_flagged_teams": sorted(late_conceded_flagged_teams),
                "video_filtered_matches": video_filtered_matches,
                "gamma_tsg_prior": round(gamma_prior, 4),
            },
        }
        return self.params

    def _build_score_matrix(
        self, lambda_val: float, mu_val: float, rho: float, max_goals: int = 10
    ) -> np.ndarray:
        score_matrix = np.zeros((max_goals + 1, max_goals + 1))
        for x in range(max_goals + 1):
            px = poisson.pmf(x, lambda_val)
            for y in range(max_goals + 1):
                py = poisson.pmf(y, mu_val)
                prob = self.tau(x, y, lambda_val, mu_val, rho) * px * py
                score_matrix[x, y] = max(prob, 0.0)

        total = score_matrix.sum()
        if total > 0:
            score_matrix /= total
        return score_matrix

    def predict_match_probabilities(
        self, home_team: str, away_team: str, max_goals: int = 10
    ) -> dict[str, Any]:
        if not self.params:
            raise ValueError("Model is not fitted yet.")
        if home_team not in self.params["alpha"] or away_team not in self.params["alpha"]:
            raise KeyError(f"Unknown team(s): {home_team}, {away_team}")

        home_alpha = self.params["alpha"][home_team]
        away_alpha = self.params["alpha"][away_team]
        home_beta = self.params["beta"][home_team]
        away_beta = self.params["beta"][away_team]
        gamma = self.params["gamma"]
        rho = self.params["rho"]

        lambda_val = float(np.exp(home_alpha + away_beta + gamma))
        mu_val = float(np.exp(away_alpha + home_beta))

        score_matrix = self._build_score_matrix(lambda_val, mu_val, rho, max_goals=max_goals)

        home_win_prob = float(np.sum(np.tril(score_matrix, -1)))
        draw_prob = float(np.sum(np.diag(score_matrix)))
        away_win_prob = float(np.sum(np.triu(score_matrix, 1)))

        return {
            "home_team": home_team,
            "away_team": away_team,
            "expected_home_goals": round(lambda_val, 4),
            "expected_away_goals": round(mu_val, 4),
            "prob_home_win": round(home_win_prob, 4),
            "prob_draw": round(draw_prob, 4),
            "prob_away_win": round(away_win_prob, 4),
            "home_attack_alpha": round(home_alpha, 4),
            "away_attack_alpha": round(away_alpha, 4),
            "home_defense_beta": round(home_beta, 4),
            "away_defense_beta": round(away_beta, 4),
            "home_advantage_gamma": round(gamma, 4),
            "score_dependence_rho": round(rho, 4),
        }

    def predict_scoreline_matrix(
        self, home_team: str, away_team: str, display_max_goals: int = 4
    ) -> dict[str, Any]:
        """Return both W/D/L probabilities and a 0..display_max_goals scoreline grid."""
        pred = self.predict_match_probabilities(home_team, away_team, max_goals=10)
        lambda_val = pred["expected_home_goals"]
        mu_val = pred["expected_away_goals"]
        rho = pred["score_dependence_rho"]

        matrix = self._build_score_matrix(lambda_val, mu_val, rho, max_goals=10)
        grid = []
        top_scores = []
        for h in range(display_max_goals + 1):
            row = []
            for a in range(display_max_goals + 1):
                p = round(float(matrix[h, a]), 4)
                row.append(p)
                top_scores.append({"home": h, "away": a, "prob": p})
            grid.append(row)

        top_scores.sort(key=lambda s: s["prob"], reverse=True)
        return {
            **pred,
            "scoreline_matrix": grid,
            "top_scorelines": top_scores[:5],
        }

    def predict_in_play_probabilities(
        self,
        home_team: str,
        away_team: str,
        current_home_goals: int,
        current_away_goals: int,
        minute: int,
        max_remaining_goals: int = 8,
    ) -> dict[str, Any]:
        """Compute live in-play Win/Draw/Loss probabilities conditioned on current scoreline."""
        if not self.params:
            raise ValueError("Model is not fitted yet.")

        rem_frac = max(0.0, (90.0 - min(minute, 90)) / 90.0)
        base = self.predict_match_probabilities(home_team, away_team)

        if rem_frac <= 1e-6:
            if current_home_goals > current_away_goals:
                hw, dr, aw = 1.0, 0.0, 0.0
            elif current_home_goals == current_away_goals:
                hw, dr, aw = 0.0, 1.0, 0.0
            else:
                hw, dr, aw = 0.0, 0.0, 1.0
            return {
                "prob_home_win": hw,
                "prob_draw": dr,
                "prob_away_win": aw,
                "remaining_expected_home_goals": 0.0,
                "remaining_expected_away_goals": 0.0,
            }

        rem_lambda = base["expected_home_goals"] * rem_frac
        rem_mu = base["expected_away_goals"] * rem_frac
        rho = base["score_dependence_rho"] * rem_frac

        rem_matrix = self._build_score_matrix(
            rem_lambda, rem_mu, rho, max_goals=max_remaining_goals
        )

        hw = dr = aw = 0.0
        for dh in range(max_remaining_goals + 1):
            for da in range(max_remaining_goals + 1):
                p = float(rem_matrix[dh, da])
                final_h = current_home_goals + dh
                final_a = current_away_goals + da
                if final_h > final_a:
                    hw += p
                elif final_h == final_a:
                    dr += p
                else:
                    aw += p

        return {
            "prob_home_win": round(hw, 4),
            "prob_draw": round(dr, 4),
            "prob_away_win": round(aw, 4),
            "remaining_expected_home_goals": round(rem_lambda, 3),
            "remaining_expected_away_goals": round(rem_mu, 3),
        }
