from fastapi import APIRouter
from domain import loan_routes, survey_routes

router = APIRouter()
router.include_router(survey_routes.router)
router.include_router(loan_routes.router)
