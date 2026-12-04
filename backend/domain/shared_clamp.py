from hashlib import sha256
import json
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field
from psycopg.types.json import Jsonb

from core.errors import DomainError
from domain.bands import BANDS
from domain.panels import latest, out_loan, panel, reserved
from domain.quantiles import forecast_bands
from domain.surveys import CORNERS, notes

CODE = r"^[A-Z][A-Z0-9-]{2,29}$"
MIN_PANELS = 2
MAX_PANELS = 8
MIN_SAMPLES = 12
MIN_PER_BAND = 2


class TrialForm(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    panels: list[Annotated[str, Field(pattern=CODE)]] = Field(
        min_length=MIN_PANELS, max_length=MAX_PANELS
    )


class SealForm(TrialForm):
    ref: str = Field(pattern=CODE)
    venue: str = Field(min_length=3, max_length=60)
    trial_digest: str = Field(pattern=r"^[0-9a-f]{64}$")


def _canonical(payload) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def _digest(payload) -> str:
    return sha256(_canonical(payload).encode()).hexdigest()


def _bands(item):
    return [
        {"lower": int(row["lower"]), "upper": int(row["upper"]),
         "count": int(row["count"]), "q90_mm": round(float(row["q90_mm"]), 5)}
        for row in item["bands"]
    ]


def basis_evidence(basis):
    """What a sealed loan keeps about the shared band and each panel's fit."""
    return {
        "bar_code": basis["bar_code"],
        "band": dict(basis["band"]),
        "minimum_margin_mm": basis["minimum_margin_mm"],
        "panels": [
            {
                "panel_code": item["panel_code"],
                "survey_ref": item["survey_ref"],
                "setting_pct": int(item["setting_pct"]),
                "gap_limit_mm": round(float(item["gap_limit_mm"]), 3),
                "sample_count": int(item["sample_count"]),
                "sample_digest": item["sample_digest"],
                "q90_mm": item["q90_mm"],
                "margin_mm": item["margin_mm"],
                "bands": _bands(item),
            }
            for item in basis["panels"]
        ],
    }


def basis_digest(basis):
    return _digest(basis_evidence(basis))


def _panel_basis(conn, code):
    item = panel(conn, code)
    current = latest(conn, code)
    if current is None:
        raise DomainError(409, f"Panel {code} has no measured survey")
    ref = current["ref"]
    stored = conn.execute(
        "SELECT * FROM aperture_forecasts WHERE survey_ref=%s", (ref,),
    ).fetchone()
    if stored is None:
        measures = notes(conn, ref)
        if not measures:
            raise DomainError(409, f"Panel {code} has no measured survey")
        bands = forecast_bands(measures)
        sample_count = len(measures)
        sample_digest = sha256(
            json.dumps(measures, sort_keys=True, default=str).encode()
        ).hexdigest()
        missing = sorted(set(CORNERS) - {row["corner"] for row in measures})
    else:
        bands = stored["gaps_by_band"]
        sample_count = stored["sample_count"]
        sample_digest = stored["sample_digest"]
        missing = stored["missing_corners"]
    if missing:
        raise DomainError(409, f"Panel {code} is missing corner {missing[0]}")
    if int(sample_count) < MIN_SAMPLES:
        raise DomainError(409, f"Panel {code} has too few measured gaps to fit")
    return {
        "panel_code": code,
        "survey_ref": ref,
        "setting_pct": current["setting_pct"],
        "gap_limit_mm": item["gap_limit_mm"],
        "sample_count": int(sample_count),
        "sample_digest": sample_digest,
        "bands": bands,
    }


def shared_band(basis):
    """Largest worst-panel margin wins; an exact tie keeps the lower band."""
    chosen = None
    for index, (lower, upper) in enumerate(BANDS):
        margins = []
        for item in basis["panels"]:
            reading = item["bands"][index]
            limit = float(item["gap_limit_mm"])
            gap = float(reading["q90_mm"])
            if int(reading["count"]) < MIN_PER_BAND or gap > limit:
                margins = None
                break
            margins.append(round(limit - gap, 5))
        if margins is None:
            continue
        floor = round(min(margins), 5)
        if chosen is None or floor > chosen["minimum_margin_mm"]:
            chosen = {"index": index, "lower": lower, "upper": upper,
                      "minimum_margin_mm": floor, "margins": margins}
    if chosen is None:
        raise DomainError(409, "No shared clamp band stays within every panel's gap limit")
    for item, margin in zip(basis["panels"], chosen["margins"]):
        reading = item["bands"][chosen["index"]]
        item["q90_mm"] = round(float(reading["q90_mm"]), 5)
        item["margin_mm"] = margin
    basis["band"] = {key: chosen[key] for key in ("index", "lower", "upper")}
    basis["minimum_margin_mm"] = chosen["minimum_margin_mm"]
    return basis


def fit(conn, bar_code, panel_codes):
    if len(set(panel_codes)) != len(panel_codes):
        raise DomainError(409, "A panel cannot appear twice on one clamp bar loan")
    basis = {"bar_code": bar_code, "panels": [
        _panel_basis(conn, code) for code in sorted(panel_codes)
    ]}
    return shared_band(basis)


def trial(conn, bar_code, form):
    basis = fit(conn, bar_code, form.panels)
    return {**basis_evidence(basis), "basis_digest": basis_digest(basis)}


def _display(row, panels):
    return {**row, "panels": [
        {key: item[key] for key in (
            "panel_code", "survey_ref", "setting_pct", "gap_limit_mm", "sample_count",
            "sample_digest", "q90_mm", "margin_mm", "bands",
        )}
        for item in panels
    ]}


def sealed(conn, ref):
    row = conn.execute("SELECT * FROM clamp_bar_loans WHERE ref=%s", (ref,)).fetchone()
    if row is None:
        raise DomainError(404, "Clamp bar loan not found")
    panels = conn.execute(
        "SELECT * FROM clamp_bar_loan_panels WHERE loan_ref=%s ORDER BY panel_code", (ref,),
    ).fetchall()
    return _display(row, panels)


def seal(conn, bar_code, form, actor):
    # Serialize retries of the same loan reference; a timeout retry returns the
    # already sealed result instead of releasing the bar a second time.
    conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"clamp-bar-loan:{form.ref}",))
    request_digest = _digest({
        "ref": form.ref, "bar_code": bar_code, "venue": form.venue,
        "panels": sorted(form.panels), "trial_digest": form.trial_digest,
    })
    existing = conn.execute("SELECT * FROM clamp_bar_loans WHERE ref=%s", (form.ref,)).fetchone()
    if existing is not None:
        if existing["request_digest"] != request_digest:
            raise DomainError(409, "Loan reference already seals another clamp bar request")
        return sealed(conn, form.ref)

    # Lock every panel row in a fixed order so contending orders cannot deadlock.
    for code in sorted(form.panels):
        panel(conn, code, lock=True)
    for code in sorted(form.panels):
        if out_loan(conn, code) or reserved(conn, code):
            raise DomainError(409, f"Panel {code} is already out or on another clamp bar loan")

    basis = fit(conn, bar_code, form.panels)
    digest = basis_digest(basis)
    if digest != form.trial_digest:
        raise DomainError(409, "A panel was re-measured or lent after the trial clamp band fit")

    conn.execute(
        """INSERT INTO clamp_bar_loans
           (ref,bar_code,venue,band_index,band_lower,band_upper,minimum_margin_mm,
            basis_digest,request_digest,released_by)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (form.ref, bar_code, form.venue, basis["band"]["index"], basis["band"]["lower"],
         basis["band"]["upper"], basis["minimum_margin_mm"], digest, request_digest, actor),
    )
    with conn.cursor() as cursor:
        cursor.executemany(
            """INSERT INTO clamp_bar_loan_panels
               (loan_ref,panel_code,survey_ref,setting_pct,gap_limit_mm,sample_count,
                sample_digest,q90_mm,margin_mm,bands)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            [(form.ref, item["panel_code"], item["survey_ref"], item["setting_pct"],
              item["gap_limit_mm"], item["sample_count"], item["sample_digest"],
              item["q90_mm"], item["margin_mm"], Jsonb(_bands(item)))
             for item in basis["panels"]],
        )
    return sealed(conn, form.ref)
