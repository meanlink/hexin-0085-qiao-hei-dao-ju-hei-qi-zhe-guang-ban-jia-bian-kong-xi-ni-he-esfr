from fastapi.encoders import jsonable_encoder
from core.errors import DomainError
from domain.forecasts import score


def run(conn, kind, payload):
    if kind != "fit_clip_aperture_quantile":
        raise DomainError(400, "Worker action is unavailable")
    return jsonable_encoder(score(conn, payload["ref"]))
