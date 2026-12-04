from core.errors import DomainError


def panel(conn, code, lock=False):
    query = "SELECT * FROM blackout_panels WHERE code=%s"
    found = conn.execute(query + (" FOR UPDATE" if lock else ""), (code,)).fetchone()
    if found is None:
        raise DomainError(404, "Replica blackout panel not found")
    return found


def latest(conn, code):
    return conn.execute(
        "SELECT * FROM clamp_surveys WHERE panel_code=%s ORDER BY version DESC LIMIT 1", (code,),
    ).fetchone()


def out_loan(conn, code):
    return conn.execute(
        "SELECT * FROM gallery_loans WHERE panel_code=%s AND state<>'returned'", (code,),
    ).fetchone()


def reserved(conn, code):
    return conn.execute(
        "SELECT * FROM clamp_bar_loan_panels WHERE panel_code=%s", (code,),
    ).fetchone()
