from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from core.errors import DomainError
from domain.panels import latest, out_loan, panel, reserved

CORNERS = ("NW", "NE", "SW", "SE")


class ClampGap(BaseModel):
    corner: Literal["NW", "NE", "SW", "SE"]
    dial_pct: int = Field(ge=0, le=100)
    progress: Decimal = Field(ge=0, le=1, decimal_places=3)
    gap_mm: Decimal = Field(ge=0, le=15, decimal_places=3)


class SurveyForm(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    ref: str = Field(pattern=r"^[A-Z][A-Z0-9-]{2,29}$")
    setting_pct: int = Field(ge=0, le=100)
    gaps: list[ClampGap] = Field(min_length=12, max_length=120)


def survey(conn, ref, lock=False):
    query = "SELECT * FROM clamp_surveys WHERE ref=%s"
    row = conn.execute(query + (" FOR UPDATE" if lock else ""), (ref,)).fetchone()
    if row is None:
        raise DomainError(404, "Clamp-edge survey not found")
    return row


def notes(conn, ref):
    return conn.execute(
        "SELECT * FROM clamp_gap_notes WHERE survey_ref=%s ORDER BY corner,dial_pct,progress", (ref,),
    ).fetchall()


def record(conn, code, form, actor):
    panel(conn, code, lock=True)
    if out_loan(conn, code):
        raise DomainError(409, "Return the borrowed panel before recording a new baseline survey")
    if reserved(conn, code):
        raise DomainError(409, "A sealed clamp bar loan holds this panel; it cannot be re-measured")
    current = latest(conn, code)
    keys = {(row.corner, row.dial_pct, row.progress) for row in form.gaps}
    if len(keys) != len(form.gaps):
        raise DomainError(409, "The same corner and gauge position cannot appear twice")
    inserted = conn.execute(
        """INSERT INTO clamp_surveys (ref,panel_code,version,setting_pct,recorded_by)
           VALUES (%s,%s,%s,%s,%s) RETURNING *""",
        (form.ref, code, current["version"] + 1 if current else 1, form.setting_pct, actor),
    ).fetchone()
    with conn.cursor() as cursor:
        cursor.executemany(
            """INSERT INTO clamp_gap_notes (survey_ref,corner,dial_pct,progress,gap_mm)
               VALUES (%s,%s,%s,%s,%s)""",
            [(form.ref, mark.corner, mark.dial_pct, mark.progress, mark.gap_mm) for mark in form.gaps],
        )
    return inserted
