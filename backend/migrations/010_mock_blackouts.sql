CREATE TABLE blackout_panels (
    code text PRIMARY KEY,
    stage text NOT NULL,
    asset_plate text NOT NULL UNIQUE,
    gap_limit_mm numeric(5,3) NOT NULL CHECK (gap_limit_mm > 0)
);
CREATE TABLE clamp_surveys (
    ref text PRIMARY KEY,
    panel_code text NOT NULL REFERENCES blackout_panels(code),
    version smallint NOT NULL CHECK (version >= 1),
    setting_pct smallint NOT NULL CHECK (setting_pct BETWEEN 0 AND 100),
    recorded_by text NOT NULL,
    UNIQUE (panel_code,version)
);
CREATE TABLE clamp_gap_notes (
    survey_ref text NOT NULL REFERENCES clamp_surveys(ref),
    corner text NOT NULL CHECK (corner IN ('NW','NE','SW','SE')),
    dial_pct smallint NOT NULL CHECK (dial_pct BETWEEN 0 AND 100),
    progress numeric(4,3) NOT NULL CHECK (progress BETWEEN 0 AND 1),
    gap_mm numeric(5,3) NOT NULL CHECK (gap_mm BETWEEN 0 AND 15),
    PRIMARY KEY (survey_ref,corner,dial_pct,progress)
);
