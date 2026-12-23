CREATE TABLE IF NOT EXISTS snapshots (
    snapshot_id VARCHAR PRIMARY KEY,
    archive_path VARCHAR NOT NULL,
    spec JSON NOT NULL
);

CREATE TABLE IF NOT EXISTS experiments (
    experiment_id VARCHAR PRIMARY KEY,
    snapshot_id VARCHAR NOT NULL REFERENCES snapshots(snapshot_id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    spec JSON NOT NULL,
    execution_provenance JSON NOT NULL
);

CREATE SEQUENCE IF NOT EXISTS lifecycle_sequence;

CREATE TABLE IF NOT EXISTS experiment_events (
    event_id BIGINT PRIMARY KEY DEFAULT nextval('lifecycle_sequence'),
    experiment_id VARCHAR NOT NULL REFERENCES experiments(experiment_id),
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    status VARCHAR NOT NULL CHECK (status IN ('registered', 'running', 'failed', 'completed')),
    detail VARCHAR
);

CREATE TABLE IF NOT EXISTS simulation_runs (
    experiment_id VARCHAR NOT NULL REFERENCES experiments(experiment_id),
    arm VARCHAR NOT NULL CHECK (arm IN ('baseline', 'variant')),
    seed UINTEGER NOT NULL,
    n_sims INTEGER NOT NULL,
    grid_loss_multiplier DOUBLE NOT NULL,
    PRIMARY KEY (experiment_id, arm, seed)
);

CREATE TABLE IF NOT EXISTS driver_results (
    experiment_id VARCHAR NOT NULL,
    arm VARCHAR NOT NULL,
    seed UINTEGER NOT NULL,
    driver VARCHAR NOT NULL,
    expected_finish DOUBLE NOT NULL,
    win_probability DOUBLE NOT NULL,
    podium_probability DOUBLE NOT NULL,
    top10_probability DOUBLE NOT NULL,
    position_probabilities DOUBLE[] NOT NULL,
    PRIMARY KEY (experiment_id, arm, seed, driver),
    FOREIGN KEY (experiment_id, arm, seed) REFERENCES simulation_runs(experiment_id, arm, seed)
);

CREATE TABLE IF NOT EXISTS completed_results (
    experiment_id VARCHAR PRIMARY KEY REFERENCES experiments(experiment_id),
    result_sha256 VARCHAR NOT NULL
);

CREATE VIEW IF NOT EXISTS paired_driver_deltas AS
SELECT
    baseline.experiment_id,
    baseline.driver,
    baseline.seed,
    variant.expected_finish - baseline.expected_finish AS expected_finish_delta,
    variant.win_probability - baseline.win_probability AS win_probability_delta,
    variant.podium_probability - baseline.podium_probability AS podium_probability_delta,
    variant.top10_probability - baseline.top10_probability AS top10_probability_delta
FROM driver_results AS baseline
JOIN driver_results AS variant USING (experiment_id, seed, driver)
WHERE baseline.arm = 'baseline' AND variant.arm = 'variant';

CREATE VIEW IF NOT EXISTS scenario_comparisons AS
SELECT
    experiment_id,
    driver,
    count(*) AS paired_seeds,
    avg(expected_finish_delta ORDER BY seed) AS expected_finish_delta,
    stddev_samp(expected_finish_delta ORDER BY seed) AS expected_finish_delta_seed_sd,
    avg(win_probability_delta ORDER BY seed) AS win_probability_delta,
    stddev_samp(win_probability_delta ORDER BY seed) AS win_probability_delta_seed_sd,
    avg(podium_probability_delta ORDER BY seed) AS podium_probability_delta,
    stddev_samp(podium_probability_delta ORDER BY seed) AS podium_probability_delta_seed_sd,
    avg(top10_probability_delta ORDER BY seed) AS top10_probability_delta,
    stddev_samp(top10_probability_delta ORDER BY seed) AS top10_probability_delta_seed_sd
FROM paired_driver_deltas
GROUP BY experiment_id, driver;
