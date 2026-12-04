from itertools import product

from domain.surveys import CORNERS


def seed(conn):
    conn.execute(
        """INSERT INTO blackout_panels(code,stage,asset_plate,gap_limit_mm)
           VALUES ('PNL-BLK08','Puppet aperture scale model','PLATE-ORIG8',0.85)
           ON CONFLICT (code) DO NOTHING""",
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
