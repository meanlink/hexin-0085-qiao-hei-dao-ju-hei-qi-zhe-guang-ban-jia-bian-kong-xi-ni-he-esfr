from pydantic import BaseModel, ConfigDict, Field

from core.errors import DomainError
from domain.loans import history, loan


class PhotoForm(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    photo_ref: str = Field(pattern=r"^[A-Z][A-Z0-9-]{2,29}$")
    observed_plate: str = Field(pattern=r"^[A-Z][A-Z0-9-]{2,29}$")


class SignForm(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    photo_ref: str = Field(pattern=r"^[A-Z][A-Z0-9-]{2,29}$")


def record(conn, ref, form, actor):
    current = loan(conn, ref, lock=True)
    if current["state"] not in ("out", "plate_mismatch"):
        raise DomainError(409, "Loan already has a matching return photo or signed receipt")
    original = form.observed_plate == current["original_plate"]
    conn.execute(
        """INSERT INTO return_photos (photo_ref,loan_ref,observed_plate,check_result,captured_by)
           VALUES (%s,%s,%s,%s,%s)""",
        (form.photo_ref, ref, form.observed_plate, "original" if original else "plate_mismatch", actor),
    )
    conn.execute(
        "UPDATE gallery_loans SET state=%s WHERE ref=%s",
        ("awaiting_return_sign" if original else "plate_mismatch", ref),
    )
    return history(conn, ref)


def approve(conn, ref, photo_ref, actor):
    current = loan(conn, ref, lock=True)
    evidence = conn.execute(
        "SELECT * FROM return_photos WHERE loan_ref=%s AND photo_ref=%s", (ref, photo_ref),
    ).fetchone()
    if current["state"] != "awaiting_return_sign" or not evidence or evidence["check_result"] != "original":
        raise DomainError(409, "Return sign must reference this loan's matching original-plate photo")
    conn.execute(
        "UPDATE gallery_loans SET state='returned',signed_by=%s,signed_photo_ref=%s WHERE ref=%s",
        (actor, photo_ref, ref),
    )
    return history(conn, ref)
