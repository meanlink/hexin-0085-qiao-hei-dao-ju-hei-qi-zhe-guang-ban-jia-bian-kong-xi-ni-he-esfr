from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from core.jobs import enqueue
from domain.forecasts import forecast
from domain.panels import latest, out_loan, panel, reserved
from domain.surveys import SurveyForm, notes, record, survey

router = APIRouter(tags=["Blackout clip gauges and aperture quantiles"])


@router.get("/panels/{code}")
def inventory(code: str, _user=Depends(allow())):
    with transaction() as conn:
        return {**panel(conn, code), "latest_survey": latest(conn, code),
                "open_loan": out_loan(conn, code), "clamp_bar_reservation": reserved(conn, code)}


@router.post("/panels/{code}/surveys", status_code=201)
def capture(code: str, form: SurveyForm, user=Depends(allow("operator"))):
    with transaction() as conn:
        return record(conn, code, form, user["username"])


@router.get("/surveys/{ref}")
def survey_points(ref: str, _user=Depends(allow())):
    with transaction() as conn:
        return {**survey(conn, ref), "gaps": notes(conn, ref)}


@router.post("/surveys/{ref}/quantile", status_code=202)
def model(ref: str, _user=Depends(allow("operator"))):
    with transaction() as conn:
        survey(conn, ref)
        return enqueue(conn, "fit_clip_aperture_quantile", {"ref": ref})


@router.get("/surveys/{ref}/quantile")
def model_result(ref: str, _user=Depends(allow())):
    with transaction() as conn:
        return forecast(conn, ref)
