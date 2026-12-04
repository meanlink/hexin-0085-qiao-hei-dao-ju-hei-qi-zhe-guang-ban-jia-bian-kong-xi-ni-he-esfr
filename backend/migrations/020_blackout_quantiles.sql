CREATE TABLE aperture_forecasts (
    survey_ref text PRIMARY KEY REFERENCES clamp_surveys(ref),
    sample_count smallint NOT NULL CHECK (sample_count >= 12),
    sample_digest char(64) NOT NULL,
    target_q90_mm numeric(8,5) NOT NULL CHECK (target_q90_mm >= 0),
    gaps_by_band jsonb NOT NULL,
    missing_corners jsonb NOT NULL,
    disposition text NOT NULL CHECK (disposition IN ('reviewable','needs_corners','excess_gap'))
);
