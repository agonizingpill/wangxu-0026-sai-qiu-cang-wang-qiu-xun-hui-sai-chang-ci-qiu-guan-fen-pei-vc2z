CREATE TABLE lot_recheck_jobs (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_id bigint NOT NULL UNIQUE REFERENCES jobs(id),
    lot text NOT NULL REFERENCES ball_lots(code),
    match_code text REFERENCES tournament_matches(code),
    target_open_minutes integer NOT NULL CHECK (target_open_minutes BETWEEN 15 AND 160),
    target_humidity_pct integer NOT NULL CHECK (target_humidity_pct BETWEEN 20 AND 95),
    status text NOT NULL CHECK (status IN ('running', 'succeeded', 'failed')),
    decision text CHECK (decision IS NULL OR decision IN ('qualified', 'hold')),
    passing_cans integer,
    total_cans integer,
    evidence_sha256 text,
    detail text,
    created_at timestamptz NOT NULL DEFAULT now(),
    completed_at timestamptz
);
CREATE INDEX lot_recheck_jobs_lot ON lot_recheck_jobs(lot, id DESC);
CREATE TABLE can_recheck_results (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    recheck_id bigint NOT NULL REFERENCES lot_recheck_jobs(id) ON DELETE CASCADE,
    sample_can text NOT NULL REFERENCES ball_cans(code),
    can_index integer NOT NULL CHECK (can_index >= 1),
    observations integer NOT NULL,
    mean_rebound_cm numeric(6, 3),
    std_cm numeric(6, 3),
    lower_cm numeric(6, 3),
    upper_cm numeric(6, 3),
    status text NOT NULL CHECK (
        status IN ('pass', 'outside_interval', 'outside_coverage', 'insufficient_readings')
    ),
    detail text,
    UNIQUE (recheck_id, sample_can)
);
CREATE TABLE match_lot_qualifications (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    match_code text NOT NULL REFERENCES tournament_matches(code),
    lot text NOT NULL REFERENCES ball_lots(code),
    recheck_id bigint NOT NULL REFERENCES lot_recheck_jobs(id),
    job_id bigint NOT NULL UNIQUE REFERENCES jobs(id),
    decision text NOT NULL CHECK (decision IN ('qualified', 'hold', 'superseded')),
    evidence_sha256 text NOT NULL,
    target_open_minutes integer NOT NULL,
    target_humidity_pct integer NOT NULL,
    passing_cans integer NOT NULL,
    total_cans integer NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    superseded_at timestamptz
);
CREATE UNIQUE INDEX one_active_qualified_per_match_lot
    ON match_lot_qualifications(match_code, lot) WHERE decision = 'qualified';
CREATE INDEX match_lot_qualifications_lot ON match_lot_qualifications(lot);
