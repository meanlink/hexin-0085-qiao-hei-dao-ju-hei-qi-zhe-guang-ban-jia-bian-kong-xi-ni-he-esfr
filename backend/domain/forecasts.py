from hashlib import sha256
import json

from psycopg.types.json import Jsonb
from core.errors import DomainError
from domain.panels import panel
from domain.quantiles import estimate
from domain.surveys import CORNERS, notes, survey


def forecast(conn, ref):
    row = conn.execute("SELECT * FROM aperture_forecasts WHERE survey_ref=%s", (ref,)).fetchone()
    if row is None:
        raise DomainError(404, "No aperture forecast for this survey")
    return row


def score(conn, ref):
    item = survey(conn, ref, lock=True)
    if conn.execute("SELECT 1 FROM aperture_forecasts WHERE survey_ref=%s", (ref,)).fetchone():
        return forecast(conn, ref)
    measures = notes(conn, ref)
    q90, bands = estimate(measures, item["setting_pct"])
    missing = sorted(set(CORNERS) - {r["corner"] for r in measures})
    limit = panel(conn, item["panel_code"])["gap_limit_mm"]
    outcome = "needs_corners" if missing else ("excess_gap" if float(limit) < q90 else "reviewable")
    digest = sha256(json.dumps(measures, sort_keys=True, default=str).encode()).hexdigest()
    return conn.execute(
        """INSERT INTO aperture_forecasts
           (survey_ref,sample_count,sample_digest,target_q90_mm,gaps_by_band,missing_corners,disposition)
           VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
        (ref, len(measures), digest, q90, Jsonb(bands), Jsonb(missing), outcome),
    ).fetchone()
