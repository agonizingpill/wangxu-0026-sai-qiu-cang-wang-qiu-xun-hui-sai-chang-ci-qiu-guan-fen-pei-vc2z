CREATE TABLE bounce_observations (
    sample_can text NOT NULL REFERENCES ball_cans(code),
    open_minutes integer NOT NULL CHECK (open_minutes BETWEEN 0 AND 240),
    humidity_pct integer NOT NULL CHECK (humidity_pct BETWEEN 0 AND 100),
    drop_height_cm integer NOT NULL DEFAULT 254 CHECK (drop_height_cm = 254),
    rebound_cm numeric(5,2) NOT NULL CHECK (rebound_cm BETWEEN 50 AND 250),
    test_ref text NOT NULL UNIQUE,
    PRIMARY KEY (sample_can,open_minutes,humidity_pct)
);
CREATE TABLE tournament_matches (
    code text PRIMARY KEY,
    court text NOT NULL REFERENCES tournament_courts(code),
    warmup_at timestamptz NOT NULL,
    closes_at timestamptz NOT NULL CHECK (closes_at > warmup_at),
    planned_open_minutes integer NOT NULL CHECK (planned_open_minutes BETWEEN 15 AND 160),
    humidity_pct integer NOT NULL CHECK (humidity_pct BETWEEN 20 AND 95),
    sets integer NOT NULL CHECK (sets IN (3,5))
);
