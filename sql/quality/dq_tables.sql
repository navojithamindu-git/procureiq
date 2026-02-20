-- Data quality tracking tables

-- One row per pipeline run
CREATE TABLE IF NOT EXISTS quality.dq_run (
    run_id          BIGSERIAL PRIMARY KEY,
    batch_id        VARCHAR(50) NOT NULL,
    dag_run_id      VARCHAR(250),
    started_at      TIMESTAMP NOT NULL DEFAULT NOW(),
    finished_at     TIMESTAMP,
    total_records   INTEGER,
    failed_records  INTEGER,
    status          VARCHAR(20)  -- 'RUNNING' | 'PASSED' | 'FAILED'
);

-- One row per DQ issue detected
CREATE TABLE IF NOT EXISTS quality.dq_issues (
    issue_id        BIGSERIAL PRIMARY KEY,
    run_id          BIGINT REFERENCES quality.dq_run(run_id),
    batch_id        VARCHAR(50),
    table_name      VARCHAR(200),
    column_name     VARCHAR(200),
    check_name      VARCHAR(200) NOT NULL,   -- e.g. 'null_check', 'amount_negative'
    severity        VARCHAR(10)  NOT NULL,   -- 'ERROR' | 'WARN'
    record_count    INTEGER,
    sample_value    TEXT,
    detected_at     TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_dq_issues_run_id
    ON quality.dq_issues(run_id);

CREATE INDEX IF NOT EXISTS idx_dq_issues_batch
    ON quality.dq_issues(batch_id);
