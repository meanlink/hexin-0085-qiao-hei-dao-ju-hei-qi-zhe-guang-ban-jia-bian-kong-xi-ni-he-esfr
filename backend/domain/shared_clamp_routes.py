from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain.shared_clamp import SealForm, TrialForm, seal, sealed, trial

router = APIRouter(tags=["Shared clamp bar group loan"])


@router.post("/clamp-bars/{bar_code}/trials")
def run_trial(bar_code: str, form: TrialForm, _user=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return trial(conn, bar_code, form)


@router.post("/clamp-bars/{bar_code}/loans", status_code=201)
def release(bar_code: str, form: SealForm, user=Depends(allow("admin"))):
    with transaction() as conn:
        return seal(conn, bar_code, form, user["username"])


@router.get("/clamp-bar-loans/{ref}")
def receipt(ref: str, _user=Depends(allow())):
    with transaction() as conn:
        return sealed(conn, ref)
