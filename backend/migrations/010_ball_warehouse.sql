CREATE TABLE tournament_courts (
    code text PRIMARY KEY,
    venue text NOT NULL,
    surface text NOT NULL CHECK (surface IN ('hard','clay'))
);
CREATE TABLE ball_lots (
    code text PRIMARY KEY,
    surface text NOT NULL CHECK (surface IN ('hard','clay')),
    source_ref text NOT NULL UNIQUE
);
CREATE TABLE ball_cans (
    code text PRIMARY KEY,
    lot text NOT NULL REFERENCES ball_lots(code),
    factory_seal text NOT NULL UNIQUE,
    category text NOT NULL CHECK (category IN ('match_stock','lab_sample'))
);
CREATE TABLE unopened_certificates (
    can_code text PRIMARY KEY REFERENCES ball_cans(code),
    witness_ref text NOT NULL UNIQUE,
    witnessed_at timestamptz NOT NULL,
    intact boolean NOT NULL,
    inspected_by text NOT NULL REFERENCES users(username)
);
