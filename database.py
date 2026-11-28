import sqlite3
from pathlib import Path

DEFAULT_DB_PATH = str(Path(__file__).resolve().parent / "football_analytics.db")


def get_connection(db_name: str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    """Return a SQLite connection with foreign keys enabled and Row factory."""
    conn = sqlite3.connect(db_name)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def _ensure_column(
    cursor: sqlite3.Cursor, table: str, column: str, definition: str
) -> None:
    """Idempotently add a column to an existing SQLite table if missing."""
    existing = {
        row[1] for row in cursor.execute(f"PRAGMA table_info({table});").fetchall()
    }
    if column not in existing:
        cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition};")


def init_db(db_name: str = DEFAULT_DB_PATH) -> None:
    conn = sqlite3.connect(db_name)
    cursor = conn.cursor()
    cursor.execute("PRAGMA foreign_keys = ON;")

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS competitions (
        competition_id VARCHAR(32) PRIMARY KEY,
        name VARCHAR(100) NOT NULL,
        country VARCHAR(50) NOT NULL,
        tier INTEGER DEFAULT 1
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS seasons (
        season_id VARCHAR(32) PRIMARY KEY,
        competition_id VARCHAR(32) NOT NULL,
        season_name VARCHAR(20) NOT NULL,
        start_date DATE,
        end_date DATE,
        FOREIGN KEY (competition_id) REFERENCES competitions(competition_id)
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS teams (
        team_id VARCHAR(32) PRIMARY KEY,
        name VARCHAR(100) NOT NULL,
        short_name VARCHAR(50),
        stadium_name VARCHAR(100),
        stadium_latitude REAL,
        stadium_longitude REAL,
        current_elo REAL DEFAULT 1500.0
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS players (
        player_id VARCHAR(32) PRIMARY KEY,
        current_team_id VARCHAR(32),
        name VARCHAR(100) NOT NULL,
        birth_date DATE,
        nationality VARCHAR(50),
        primary_position VARCHAR(20),
        market_value_eur REAL,
        reep_wikidata_id VARCHAR(32),
        contract_expiry DATE,
        dominant_foot VARCHAR(10),
        youth_caps INTEGER DEFAULT 0,
        is_u23_eligible BOOLEAN DEFAULT 0,
        minutes_played INTEGER DEFAULT 0,
        FOREIGN KEY (current_team_id) REFERENCES teams(team_id)
    );
    """)

    # Idempotent migrations for existing databases created prior to Liga 1 upgrade
    _ensure_column(cursor, "players", "contract_expiry", "DATE")
    _ensure_column(cursor, "players", "dominant_foot", "VARCHAR(10)")
    _ensure_column(cursor, "players", "youth_caps", "INTEGER DEFAULT 0")
    _ensure_column(cursor, "players", "is_u23_eligible", "BOOLEAN DEFAULT 0")
    _ensure_column(cursor, "players", "minutes_played", "INTEGER DEFAULT 0")

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS matches (
        match_id VARCHAR(64) PRIMARY KEY,
        season_id VARCHAR(32) NOT NULL,
        home_team_id VARCHAR(32) NOT NULL,
        away_team_id VARCHAR(32) NOT NULL,
        match_date DATETIME NOT NULL,
        matchday INTEGER,
        home_score INTEGER,
        away_score INTEGER,
        status VARCHAR(20) DEFAULT 'SCHEDULED',
        referee VARCHAR(100),
        FOREIGN KEY (season_id) REFERENCES seasons(season_id),
        FOREIGN KEY (home_team_id) REFERENCES teams(team_id),
        FOREIGN KEY (away_team_id) REFERENCES teams(team_id)
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS match_team_stats (
        stat_id INTEGER PRIMARY KEY AUTOINCREMENT,
        match_id VARCHAR(64) NOT NULL,
        team_id VARCHAR(32) NOT NULL,
        is_home BOOLEAN NOT NULL,
        possession_pct REAL,
        shots_total INTEGER,
        shots_on_target INTEGER,
        corners INTEGER,
        fouls INTEGER,
        xg REAL,
        xga REAL,
        ppda REAL,
        field_tilt REAL,
        FOREIGN KEY (match_id) REFERENCES matches(match_id),
        FOREIGN KEY (team_id) REFERENCES teams(team_id)
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS match_actions_spadl (
        action_id VARCHAR(64) PRIMARY KEY,
        match_id VARCHAR(64) NOT NULL,
        team_id VARCHAR(32) NOT NULL,
        player_id VARCHAR(32) NOT NULL,
        period_id INTEGER NOT NULL,
        time_seconds REAL NOT NULL,
        start_x REAL NOT NULL,
        start_y REAL NOT NULL,
        end_x REAL,
        end_y REAL,
        action_type VARCHAR(50) NOT NULL,
        result VARCHAR(20) NOT NULL,
        xt_value REAL,
        vaep_offensive REAL,
        vaep_defensive REAL,
        FOREIGN KEY (match_id) REFERENCES matches(match_id),
        FOREIGN KEY (team_id) REFERENCES teams(team_id),
        FOREIGN KEY (player_id) REFERENCES players(player_id)
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS match_predictions (
        prediction_id INTEGER PRIMARY KEY AUTOINCREMENT,
        match_id VARCHAR(64) NOT NULL UNIQUE,
        calculated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        home_attack_alpha REAL,
        away_attack_alpha REAL,
        home_defense_beta REAL,
        away_defense_beta REAL,
        home_advantage_gamma REAL,
        score_dependence_rho REAL,
        prob_home_win REAL,
        prob_draw REAL,
        prob_away_win REAL,
        expected_home_goals REAL,
        expected_away_goals REAL,
        FOREIGN KEY (match_id) REFERENCES matches(match_id)
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS entity_id_mapping (
        mapping_id INTEGER PRIMARY KEY AUTOINCREMENT,
        entity_type VARCHAR(20) NOT NULL,
        internal_id VARCHAR(64) NOT NULL,
        reep_wikidata_id VARCHAR(32),
        transfermarkt_id VARCHAR(32),
        fbref_id VARCHAR(32),
        understat_id VARCHAR(32),
        api_football_id VARCHAR(32),
        clubelo_name VARCHAR(100),
        UNIQUE(entity_type, internal_id)
    );
    """)

    # Indonesian Football Extension: TSG PT LIB Technical Report Priors
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS tsg_tactical_priors (
        prior_id INTEGER PRIMARY KEY AUTOINCREMENT,
        team_id VARCHAR(32) NOT NULL,
        season_name VARCHAR(20) NOT NULL,
        preferred_formation VARCHAR(20),
        goal_open_play_pct REAL,
        goal_set_piece_pct REAL,
        late_goal_conceded_pct REAL,
        baseline_home_advantage REAL DEFAULT 0.40,
        baseline_attack_prior REAL DEFAULT 1.0,
        baseline_defense_prior REAL DEFAULT -0.8,
        tsg_notes TEXT,
        UNIQUE(team_id, season_name),
        FOREIGN KEY (team_id) REFERENCES teams(team_id)
    );
    """)

    # Indonesian Football Extension: Post-Match Video Highlight Anomaly Adjustments
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS match_video_adjustments (
        adjustment_id INTEGER PRIMARY KEY AUTOINCREMENT,
        match_id VARCHAR(64) NOT NULL UNIQUE,
        video_highlight_url TEXT NOT NULL,
        anomaly_type VARCHAR(40) NOT NULL,
        affected_team_id VARCHAR(32),
        tactical_explanation TEXT NOT NULL,
        xg_adjustment_factor REAL DEFAULT 1.0,
        FOREIGN KEY (match_id) REFERENCES matches(match_id),
        FOREIGN KEY (affected_team_id) REFERENCES teams(team_id)
    );
    """)

    # Ensure required columns exist on match_team_stats
    _ensure_column(cursor, "match_team_stats", "xg", "REAL")
    _ensure_column(cursor, "match_team_stats", "xga", "REAL")
    _ensure_column(cursor, "match_team_stats", "ppda", "REAL")
    _ensure_column(cursor, "match_team_stats", "field_tilt", "REAL")
    _ensure_column(cursor, "match_team_stats", "fouls", "INTEGER")
    _ensure_column(cursor, "match_team_stats", "shots_on_target", "INTEGER")

    # Automated Post-Match Coaching Recommendation Cards
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS analyst_recommendation_cards (
        card_id INTEGER PRIMARY KEY AUTOINCREMENT,
        match_id VARCHAR(64) NOT NULL,
        team_id VARCHAR(32) NOT NULL,
        category VARCHAR(40) NOT NULL,
        severity VARCHAR(20) NOT NULL DEFAULT 'INFO',
        title VARCHAR(140),
        insight_text TEXT NOT NULL,
        actionable_recommendation TEXT NOT NULL,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (match_id) REFERENCES matches(match_id),
        FOREIGN KEY (team_id) REFERENCES teams(team_id)
    );
    """)

    # TSG PT LIB Opposition Vulnerability & Travel Distance Benchmarks
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS tsg_tactical_benchmarks (
        team_id VARCHAR(32) PRIMARY KEY,
        late_goal_conceded_pct REAL NOT NULL,
        set_piece_goal_pct REAL NOT NULL,
        avg_travel_distance_km REAL NOT NULL,
        conceded_0_15_pct REAL DEFAULT 11.0,
        conceded_16_30_pct REAL DEFAULT 13.0,
        conceded_31_45_pct REAL DEFAULT 15.0,
        conceded_46_60_pct REAL DEFAULT 14.0,
        conceded_61_75_pct REAL DEFAULT 16.0,
        conceded_75_90_pct REAL DEFAULT 31.0,
        danger_zones TEXT,
        FOREIGN KEY (team_id) REFERENCES teams(team_id)
    );
    """)

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_matches_date ON matches(match_date);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_matches_season ON matches(season_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_actions_match ON match_actions_spadl(match_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_actions_player ON match_actions_spadl(player_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_team_stats_team ON match_team_stats(team_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_entity_map_lookup ON entity_id_mapping(entity_type, internal_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_tsg_priors_team ON tsg_tactical_priors(team_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_video_adj_match ON match_video_adjustments(match_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_rec_cards_match ON analyst_recommendation_cards(match_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_rec_cards_team ON analyst_recommendation_cards(team_id);")

    conn.commit()
    conn.close()
    print("Database initialized and migrated successfully.")


if __name__ == "__main__":
    init_db()
