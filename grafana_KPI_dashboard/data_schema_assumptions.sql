-- Core request metrics
CREATE TABLE request_metrics (
    timestamp TIMESTAMPTZ,
    duration_ms INT,
    first_token_ms INT,
    status_code INT,
    cache_hit BOOLEAN,
    cost_usd DECIMAL,
    team VARCHAR
);

-- Evaluation results
CREATE TABLE evaluation_runs (
    run_date DATE,
    total_tests INT,
    passed_tests INT,
    factual_score DECIMAL,
    completeness_score DECIMAL,
    safety_score DECIMAL,
    regression_detected BOOLEAN
);

-- Usage and feedback
CREATE TABLE usage_events (
    timestamp TIMESTAMPTZ,
    user_id VARCHAR,
    action VARCHAR, -- e.g., 'panel_opened', 'template_applied'
    team VARCHAR,
    time_saved_minutes INT
);

CREATE TABLE feedback_events (
    timestamp TIMESTAMPTZ,
    rating VARCHAR -- 'up' or 'down'
);

-- Security
CREATE TABLE pii_scan_events (
    timestamp TIMESTAMPTZ,
    pii_detected BOOLEAN
);

CREATE TABLE audit_log_verification (
    timestamp TIMESTAMPTZ,
    hash_valid BOOLEAN
);