CREATE TABLE gallery_loans (
    ref text PRIMARY KEY,
    panel_code text NOT NULL REFERENCES blackout_panels(code),
    survey_ref text NOT NULL UNIQUE REFERENCES aperture_forecasts(survey_ref),
    venue text NOT NULL,
    original_plate text NOT NULL,
    released_by text NOT NULL REFERENCES users(username),
    state text NOT NULL DEFAULT 'out' CHECK (state IN ('out','plate_mismatch','awaiting_return_sign','returned')),
    signed_by text REFERENCES users(username),
    CHECK ((state='returned')=(signed_by IS NOT NULL))
);
CREATE UNIQUE INDEX only_one_borrowed_panel ON gallery_loans(panel_code) WHERE state<>'returned';
CREATE TABLE return_photos (
    photo_ref text PRIMARY KEY,
    loan_ref text NOT NULL REFERENCES gallery_loans(ref),
    observed_plate text NOT NULL,
    check_result text NOT NULL CHECK (check_result IN ('original','plate_mismatch')),
    captured_by text NOT NULL REFERENCES users(username),
    UNIQUE (loan_ref,photo_ref)
);

ALTER TABLE gallery_loans ADD COLUMN signed_photo_ref text;
ALTER TABLE gallery_loans ADD FOREIGN KEY (ref,signed_photo_ref) REFERENCES return_photos(loan_ref,photo_ref);
ALTER TABLE gallery_loans ADD CHECK ((state='returned')=(signed_photo_ref IS NOT NULL));
