from fastapi import APIRouter
from domain import loan_routes, shared_clamp_routes, survey_routes

router = APIRouter()
router.include_router(survey_routes.router)
router.include_router(loan_routes.router)
router.include_router(shared_clamp_routes.router)
