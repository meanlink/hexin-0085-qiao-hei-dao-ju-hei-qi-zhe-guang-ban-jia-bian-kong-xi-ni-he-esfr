from itertools import product

from domain.surveys import CORNERS

PANELS = (
    # code, asset plate, gap limit
    ("PNL-BLK08", "PLATE-ORIG8", 0.85),
    ("PNL-BLK09", "PLATE-ORIG9", 0.85),
    ("PNL-BLK10", "PLATE-ORIG10", 0.80),
)


def seed(conn):
    for code, plate, limit in PANELS:
        conn.execute(
            """INSERT INTO blackout_panels(code,stage,asset_plate,gap_limit_mm)
               VALUES (%s,'Puppet aperture scale model',%s,%s)
               ON CONFLICT (code) DO NOTHING""",
            (code, plate, limit),
        )
    conn.execute(
        """INSERT INTO clamp_surveys(ref,panel_code,version,setting_pct,recorded_by)
           VALUES ('SURVEY-OLD8','PNL-BLK08',1,45,'seed') ON CONFLICT (ref) DO NOTHING""",
    )
    with conn.cursor() as cursor:
        cursor.executemany(
            """INSERT INTO clamp_gap_notes(survey_ref,corner,dial_pct,progress,gap_mm)
               VALUES ('SURVEY-OLD8',%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
            [(corner, dial, progress, round(0.81 - dial * 0.006 + index * 0.018 + progress * 0.10, 3))
             for (index, corner), dial, progress in product(enumerate(CORNERS[:3]), (10, 30, 45, 65, 85), (0.2, 0.8))],
        )
    # Two fully measured partners for the shared clamp bar demo. Each stays
    # well inside its gap limit across all five clamp bands.
    for ref, code, dial_bias in (
        ("SURVEY-BAR9", "PNL-BLK09", 0.004),
        ("SURVEY-BARX", "PNL-BLK10", 0.008),
    ):
        conn.execute(
            """INSERT INTO clamp_surveys(ref,panel_code,version,setting_pct,recorded_by)
               VALUES (%s,%s,1,45,'seed') ON CONFLICT (ref) DO NOTHING""",
            (ref, code),
        )
        with conn.cursor() as cursor:
            cursor.executemany(
                """INSERT INTO clamp_gap_notes(survey_ref,corner,dial_pct,progress,gap_mm)
                   VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                [(ref, corner, dial, progress,
                  round(0.26 + dial * dial_bias + index * 0.015 + progress * 0.06, 3))
                 for (index, corner), dial, progress
                 in product(enumerate(CORNERS), (10, 30, 45, 65, 85), (0.2, 0.8))],
            )
