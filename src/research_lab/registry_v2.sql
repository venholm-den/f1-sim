CREATE TABLE race_evaluations (
    experiment_id VARCHAR PRIMARY KEY REFERENCES completed_results(experiment_id),
    evaluated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    evidence JSON NOT NULL,
    seed_scores JSON NOT NULL
);

CREATE TABLE cohorts (
    cohort_id VARCHAR PRIMARY KEY,
    registered_at TIMESTAMPTZ NOT NULL,
    protocol JSON NOT NULL,
    provenance JSON NOT NULL,
    inspection JSON NOT NULL
);

CREATE TABLE cohort_captures (
    cohort_id VARCHAR NOT NULL REFERENCES cohorts(cohort_id),
    year INTEGER NOT NULL,
    round INTEGER NOT NULL,
    experiment_id VARCHAR UNIQUE NOT NULL REFERENCES completed_results(experiment_id),
    captured_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (cohort_id, year, round)
);

CREATE TABLE research_reports (
    report_id VARCHAR PRIMARY KEY,
    experiment_id VARCHAR NOT NULL REFERENCES completed_results(experiment_id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    report JSON NOT NULL
);

CREATE TABLE research_deliveries (
    report_id VARCHAR PRIMARY KEY REFERENCES research_reports(report_id),
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    status VARCHAR NOT NULL,
    delivered_at TIMESTAMPTZ
);
