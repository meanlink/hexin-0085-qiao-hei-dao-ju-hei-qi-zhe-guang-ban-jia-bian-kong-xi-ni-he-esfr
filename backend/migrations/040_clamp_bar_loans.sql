CREATE TABLE clamp_bar_loans (
    ref text PRIMARY KEY,
    bar_code text NOT NULL,
    venue text NOT NULL,
    band_index smallint NOT NULL CHECK (band_index BETWEEN 0 AND 4),
    band_lower smallint NOT NULL CHECK (band_lower BETWEEN 0 AND 100),
    band_upper smallint NOT NULL CHECK (band_upper BETWEEN 0 AND 100),
    minimum_margin_mm numeric(8,5) NOT NULL CHECK (minimum_margin_mm >= 0),
    basis_digest char(64) NOT NULL,
    request_digest char(64) NOT NULL,
    released_by text NOT NULL REFERENCES users(username),
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK (band_lower < band_upper)
);

-- Each row seals one panel's fit basis under the shared clamp band. A panel
-- appears at most once, so a losing concurrent order reserves no inventory.
CREATE TABLE clamp_bar_loan_panels (
    loan_ref text NOT NULL REFERENCES clamp_bar_loans(ref),
    panel_code text NOT NULL UNIQUE REFERENCES blackout_panels(code),
    survey_ref text NOT NULL REFERENCES clamp_surveys(ref),
    setting_pct smallint NOT NULL CHECK (setting_pct BETWEEN 0 AND 100),
    gap_limit_mm numeric(5,3) NOT NULL CHECK (gap_limit_mm > 0),
    sample_count smallint NOT NULL CHECK (sample_count >= 12),
    sample_digest char(64) NOT NULL,
    q90_mm numeric(8,5) NOT NULL CHECK (q90_mm >= 0),
    margin_mm numeric(8,5) NOT NULL CHECK (margin_mm >= 0),
    bands jsonb NOT NULL,
    PRIMARY KEY (loan_ref, panel_code)
);
