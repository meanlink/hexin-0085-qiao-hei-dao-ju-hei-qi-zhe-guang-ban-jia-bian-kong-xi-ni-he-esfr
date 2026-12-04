from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain.loans import LoanForm, history, send
from domain.returns import PhotoForm, SignForm, approve, record

router = APIRouter(tags=["Exhibit loan and original plate return"])


@router.post("/panels/{code}/loans", status_code=201)
def checkout(code: str, form: LoanForm, user=Depends(allow("admin"))):
    with transaction() as conn:
        return send(conn, code, form, user["username"])


@router.get("/loans/{ref}")
def loan_history(ref: str, _user=Depends(allow())):
    with transaction() as conn:
        return history(conn, ref)


@router.post("/loans/{ref}/photos", status_code=201)
def photograph(ref: str, form: PhotoForm, user=Depends(allow("operator"))):
    with transaction() as conn:
        return record(conn, ref, form, user["username"])


@router.post("/loans/{ref}/return-sign")
def return_receipt(ref: str, form: SignForm, user=Depends(allow("admin"))):
    with transaction() as conn:
        return approve(conn, ref, form.photo_ref, user["username"])
