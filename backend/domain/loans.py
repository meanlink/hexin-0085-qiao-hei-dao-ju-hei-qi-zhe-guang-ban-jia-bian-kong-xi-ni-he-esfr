from pydantic import BaseModel, ConfigDict, Field

from core.errors import DomainError
from domain.forecasts import forecast
from domain.panels import latest, out_loan, panel, reserved


class LoanForm(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    ref: str = Field(pattern=r"^[A-Z][A-Z0-9-]{2,29}$")
    venue: str = Field(min_length=3, max_length=60)
    survey_ref: str = Field(pattern=r"^[A-Z][A-Z0-9-]{2,29}$")


def loan(conn, ref, lock=False):
    query = "SELECT * FROM gallery_loans WHERE ref=%s"
    row = conn.execute(query + (" FOR UPDATE" if lock else ""), (ref,)).fetchone()
    if row is None:
        raise DomainError(404, "Panel gallery loan not found")
    return row


def send(conn, code, form, witness):
    item = panel(conn, code, lock=True)
    newest = latest(conn, code)
    if not newest or newest["ref"] != form.survey_ref:
        raise DomainError(409, "Loan requires the newest measured panel survey")
    if forecast(conn, form.survey_ref)["disposition"] != "reviewable":
        raise DomainError(409, "Complete all corners and pass the aperture risk bound before lending")
    if out_loan(conn, code):
        raise DomainError(409, "Panel is already out on exhibition loan")
    if reserved(conn, code):
        raise DomainError(409, "Panel is held by a sealed clamp bar loan")
    return conn.execute(
        """INSERT INTO gallery_loans (ref,panel_code,survey_ref,venue,original_plate,released_by)
           VALUES (%s,%s,%s,%s,%s,%s) RETURNING *""",
        (form.ref, code, form.survey_ref, form.venue, item["asset_plate"], witness),
    ).fetchone()


def history(conn, ref):
    row = loan(conn, ref)
    row["photos"] = conn.execute(
        "SELECT * FROM return_photos WHERE loan_ref=%s ORDER BY photo_ref", (ref,),
    ).fetchall()
    return row
