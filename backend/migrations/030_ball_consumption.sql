CREATE TABLE can_allocations (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    match_code text NOT NULL REFERENCES tournament_matches(code),
    set_number integer NOT NULL CHECK (set_number BETWEEN 1 AND 5),
    can_code text NOT NULL UNIQUE REFERENCES unopened_certificates(can_code),
    prediction_job bigint NOT NULL REFERENCES jobs(id),
    replaces bigint UNIQUE REFERENCES can_allocations(id),
    issued_by text NOT NULL REFERENCES users(username)
);
CREATE UNIQUE INDEX one_initial_can ON can_allocations(match_code,set_number) WHERE replaces IS NULL;
CREATE TABLE opening_witnesses (
    allocation_id bigint PRIMARY KEY REFERENCES can_allocations(id),
    umpire_ref text NOT NULL UNIQUE,
    opened_at timestamptz NOT NULL,
    observed_seal text NOT NULL,
    recorded_by text NOT NULL REFERENCES users(username)
);
CREATE TABLE replacement_incidents (
    allocation_id bigint PRIMARY KEY REFERENCES opening_witnesses(allocation_id),
    incident_ref text NOT NULL UNIQUE,
    reason text NOT NULL CHECK (reason IN ('irregular_bounce','water_damage','ball_missing')),
    confirmed_by text NOT NULL REFERENCES users(username)
);
