"""Shared clamp bar group loan tests.

Set DATABASE_URL to a scratch PostgreSQL database (migrations are applied by
the fixture, which truncates every domain table between cases).
"""
import multiprocessing as mp
from hashlib import sha256

import pytest

from core.bootstrap import migrate
from core.db import transaction
from domain import shared_clamp as sc
from domain.panels import reserved
from domain.surveys import CORNERS
from domain.bands import band

TABLES = (
    "clamp_bar_loan_panels", "clamp_bar_loans", "gallery_loans", "return_photos",
    "aperture_forecasts", "clamp_gap_notes", "clamp_surveys", "blackout_panels",
)


class Form:
    def __init__(self, **fields):
        self.__dict__.update(fields)


@pytest.fixture()
def db():
    migrate()
    with transaction() as conn:
        for table in TABLES:
            conn.execute(f"DELETE FROM {table}")
        conn.execute(
            "INSERT INTO users(username,password,role) VALUES ('admin','x','admin')"
            " ON CONFLICT (username) DO NOTHING"
        )
        conn.execute(
            "INSERT INTO users(username,password,role) VALUES ('operator','x','operator')"
            " ON CONFLICT (username) DO NOTHING"
        )
    return transaction


def add_survey(conn, code, ref, q90_by_band, limit, version=1, corners=CORNERS, setting=45):
    conn.execute(
        "INSERT INTO blackout_panels(code,stage,asset_plate,gap_limit_mm)"
        " VALUES (%s,'demo',%s,%s) ON CONFLICT (code) DO UPDATE SET gap_limit_mm=EXCLUDED.gap_limit_mm",
        (code, "PLATE-" + code, limit),
    )
    conn.execute(
        "INSERT INTO clamp_surveys(ref,panel_code,version,setting_pct,recorded_by)"
        " VALUES (%s,%s,%s,%s,'seed')",
        (ref, code, version, setting),
    )
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO clamp_gap_notes(survey_ref,corner,dial_pct,progress,gap_mm)"
            " VALUES (%s,%s,%s,%s,%s)",
            [(ref, corner, dial, progress, round(q90_by_band[band(dial)], 3))
             for corner in corners for dial in (10, 30, 50, 70, 90) for progress in (0.2, 0.8)],
        )


def trial(conn, panels=("PNL-A", "PNL-B")):
    return sc.trial(conn, "BAR-1", Form(panels=list(panels)))


def seal(conn, basis, ref="LOAN-1", panels=("PNL-A", "PNL-B"), venue="Hall"):
    return sc.seal(conn, "BAR-1", Form(ref=ref, venue=venue, panels=list(panels),
                                      trial_digest=basis["basis_digest"]), "admin")


@pytest.fixture()
def pair(db):
    with db() as conn:
        add_survey(conn, "PNL-A", "SVY-A", [0.10, 0.20, 0.30, 0.40, 0.50], 0.62)
        add_survey(conn, "PNL-B", "SVY-B", [0.10, 0.20, 0.30, 0.40, 0.50], 0.66)


def test_picks_band_with_largest_worst_margin(db, pair):
    with db() as conn:
        basis = trial(conn)
    # worst margins by band: .52 .42 .32 .22 .12 -> band 0 wins
    assert basis["band"]["index"] == 0
    assert basis["minimum_margin_mm"] == pytest.approx(0.52)
    for panel in basis["panels"]:
        assert panel["margin_mm"] == pytest.approx(float(panel["gap_limit_mm"]) - panel["q90_mm"])


def test_missing_corner_stops_the_trial(db):
    with db() as conn:
        add_survey(conn, "PNL-A", "SVY-A", [0.10, 0.20, 0.30, 0.40, 0.50], 0.99)
        add_survey(conn, "PNL-B", "SVY-B", [0.10, 0.20, 0.30, 0.40, 0.50], 0.99,
                   corners=("NW", "NE", "SW"))
    with db() as conn, pytest.raises(Exception) as error:
        trial(conn)
    assert "missing corner" in getattr(error.value, "detail", str(error.value))


def test_no_band_within_every_limit_blocks_release(db):
    with db() as conn:
        add_survey(conn, "PNL-A", "SVY-A", [0.50, 0.55, 0.60, 0.65, 0.70], 0.40)
        add_survey(conn, "PNL-B", "SVY-B", [0.20, 0.25, 0.30, 0.35, 0.40], 0.90)
    with db() as conn, pytest.raises(Exception) as error:
        trial(conn)
    assert "No shared clamp band" in getattr(error.value, "detail", str(error.value))


def test_trial_rejects_a_panel_with_too_few_samples(db):
    with db() as conn:
        add_survey(conn, "PNL-A", "SVY-A", [0.10, 0.20, 0.30, 0.40, 0.50], 0.99)
        add_survey(conn, "PNL-B", "SVY-B", [0.10, 0.20, 0.30, 0.40, 0.50], 0.99)
        # PNL-B keeps all four corners but only the lowest dial step (8 rows),
        # below the 12-sample fit floor.
        conn.execute("DELETE FROM clamp_gap_notes WHERE survey_ref='SVY-B' AND dial_pct > 10")
    with db() as conn, pytest.raises(Exception) as error:
        trial(conn)
    assert "too few measured gaps" in getattr(error.value, "detail", str(error.value))


def test_band_skipped_when_a_panel_lacks_samples(db):
    with db() as conn:
        add_survey(conn, "PNL-A", "SVY-A", [0.10, 0.20, 0.30, 0.40, 0.50], 0.99)
        add_survey(conn, "PNL-B", "SVY-B", [0.10, 0.20, 0.30, 0.40, 0.50], 0.99)
        # band 0 keeps a single dial step (2 rows) on PNL-B, in every corner,
        # which is too thin for the band to be selected.
        conn.execute(
            "DELETE FROM clamp_gap_notes WHERE survey_ref='SVY-B' AND dial_pct = 10"
        )
    with db() as conn:
        result = trial(conn)
    assert result["band"]["index"] != 0


def test_seal_is_idempotent_for_the_same_reference(db, pair):
    with db() as conn:
        basis = trial(conn)
        first = seal(conn, basis)
    with db() as conn:
        again = seal(conn, basis, panels=("PNL-B", "PNL-A"))
        assert again["ref"] == first["ref"]
        assert again["created_at"] == first["created_at"]
        assert len(again["panels"]) == 2


def test_same_reference_different_request_conflicts(db, pair):
    with db() as conn:
        basis = trial(conn)
        seal(conn, basis)
    with db() as conn, pytest.raises(Exception) as error:
        seal(conn, basis, venue="Other")
    assert "another clamp bar request" in getattr(error.value, "detail", str(error.value))


def test_resurvey_after_trial_rejects_the_whole_order(db, pair):
    with db() as conn:
        basis = trial(conn)
    with db() as conn:
        add_survey(conn, "PNL-A", "SVY-A2", [0.10, 0.20, 0.30, 0.40, 0.50], 0.62, version=2)
    with db() as conn, pytest.raises(Exception) as error:
        seal(conn, basis)
    assert "re-measured" in getattr(error.value, "detail", str(error.value))
    with db() as conn:
        assert conn.execute("SELECT count(*) AS n FROM clamp_bar_loan_panels").fetchone()["n"] == 0


def test_losing_order_reserves_nothing(db, pair):
    with db() as conn:
        basis = trial(conn)
        seal(conn, basis, ref="LOAN-1")
    with db() as conn, pytest.raises(Exception) as error:
        seal(conn, basis, ref="LOAN-2", panels=("PNL-B", "PNL-A"))
    assert "already out or on another clamp bar loan" in getattr(
        error.value, "detail", str(error.value))
    with db() as conn:
        holders = conn.execute(
            "SELECT DISTINCT loan_ref FROM clamp_bar_loan_panels").fetchall()
        assert [row["loan_ref"] for row in holders] == ["LOAN-1"]


def test_borrowed_panel_cannot_be_reserved(db, pair):
    with db() as conn:
        basis = trial(conn)
        conn.execute(
            "INSERT INTO aperture_forecasts"
            " (survey_ref,sample_count,sample_digest,target_q90_mm,gaps_by_band,missing_corners,disposition)"
            " VALUES ('SVY-A',40,%s,0.1,'[]','[]','reviewable')",
            (sha256(b"x").hexdigest(),),
        )
        conn.execute(
            "INSERT INTO gallery_loans(ref,panel_code,survey_ref,venue,original_plate,released_by)"
            " VALUES ('LOAN-G','PNL-A','SVY-A','Gallery','PLATE-PNL-A','admin')"
        )
    with db() as conn, pytest.raises(Exception) as error:
        seal(conn, basis)
    assert "already out" in getattr(error.value, "detail", str(error.value))


def test_reserved_panel_blocks_resurvey_and_single_loan(db, pair):
    with db() as conn:
        basis = trial(conn)
        seal(conn, basis)
    with db() as conn:
        assert reserved(conn, "PNL-A") is not None
    with db() as conn:
        conn.execute(
            "INSERT INTO aperture_forecasts"
            " (survey_ref,sample_count,sample_digest,target_q90_mm,gaps_by_band,missing_corners,disposition)"
            " VALUES ('SVY-A',40,%s,0.1,'[]','[]','reviewable')",
            (sha256(b"x").hexdigest(),),
        )
    from domain.surveys import record
    from domain.loans import send

    class Survey:
        ref = "SVY-A-NEW"
        setting_pct = 45
        gaps = []

    with db() as conn, pytest.raises(Exception) as error:
        record(conn, "PNL-A", Survey(), "operator")
    assert "sealed clamp bar loan" in getattr(error.value, "detail", str(error.value))
    with db() as conn, pytest.raises(Exception) as error:
        send(conn, "PNL-A", Form(ref="LOAN-S", venue="Gallery", survey_ref="SVY-A"),
             "admin")
    assert "clamp bar loan" in getattr(error.value, "detail", str(error.value))


def _race(ref, digest, gate, queue):
    gate.wait()
    try:
        with transaction() as conn:
            result = sc.seal(conn, "BAR-1", Form(
                ref=ref, venue="Hall", panels=["PNL-A", "PNL-B"], trial_digest=digest), "admin")
        queue.put((ref, "won", len(result["panels"])))
    except Exception as exc:
        queue.put((ref, "lost", getattr(exc, "detail", str(exc))))


def test_concurrent_orders_one_winner(db, pair):
    with db() as conn:
        basis = trial(conn)
    gate = mp.Event()
    queue = mp.Queue()
    processes = [mp.Process(target=_race, args=(ref, basis["basis_digest"], gate, queue))
                 for ref in ("LOAN-C1", "LOAN-C2")]
    for process in processes:
        process.start()
    gate.set()
    for process in processes:
        process.join()
    outcomes = sorted(queue.get() for _ in processes)
    assert sorted(item[1] for item in outcomes) == ["lost", "won"]
    winner = next(item[0] for item in outcomes if item[1] == "won")
    with db() as conn:
        holders = conn.execute(
            "SELECT DISTINCT loan_ref FROM clamp_bar_loan_panels").fetchall()
        assert [row["loan_ref"] for row in holders] == [winner]
