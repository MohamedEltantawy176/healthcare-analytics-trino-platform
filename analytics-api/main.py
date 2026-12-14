import logging
import os
from contextlib import closing
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from time import perf_counter
from typing import Literal

import psycopg2
from trino.dbapi import connect as trino_connect
from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel

ROOT = Path(__file__).parent
app = FastAPI(title="Healthcare Analytics API", version="1.0.0")
log = logging.getLogger(__name__)
CENT = Decimal("0.01")

class ClinicKPI(BaseModel):
    clinic_id: int
    total_encounters: int
    completed_encounters: int
    no_shows: int
    cancellations: int
    total_invoices: int
    unbilled_encounters: int
    total_billed: str
    paid_amount: str
    no_show_rate_pct: str

class KPIResult(BaseModel):
    source: Literal["warehouse", "trino"]
    db_roundtrip_ms: float
    clinics: list[ClinicKPI]

def money(value):
    return format(Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP), "f")

def clinic_kpi(row):
    clinic, visits, completed, no_shows, cancelled, invoices, unbilled, billed, paid = row
    rate = Decimal(100) * Decimal(no_shows) / Decimal(visits) if visits else Decimal(0)
    return ClinicKPI(clinic_id=clinic, total_encounters=visits, completed_encounters=completed,
        no_shows=no_shows, cancellations=cancelled, total_invoices=invoices,
        unbilled_encounters=unbilled, total_billed=money(billed), paid_amount=money(paid),
        no_show_rate_pct=money(rate))

def warehouse_connection():
    conn = psycopg2.connect(host=os.environ["WAREHOUSE_HOST"], dbname=os.environ["WAREHOUSE_DB"],
        user=os.environ["WAREHOUSE_USER"], password=os.environ["WAREHOUSE_PASSWORD"],
        connect_timeout=5, options="-c statement_timeout=15000")
    conn.set_session(readonly=True)
    return conn

def query(source):
    start = perf_counter()
    if source == "warehouse":
        conn = warehouse_connection()
        sql = (ROOT / "warehouse.sql").read_text()
    else:
        conn = trino_connect(host=os.environ.get("TRINO_HOST", "trino"), port=8080,
            user="analytics_api", http_scheme="http", request_timeout=15, max_attempts=1)
        sql = (ROOT / "federated.sql").read_text()
    with closing(conn):
        with closing(conn.cursor()) as cursor:
            cursor.execute(sql)
            rows = cursor.fetchall()
    return KPIResult(source=source, db_roundtrip_ms=round((perf_counter()-start)*1000, 3),
        clinics=[clinic_kpi(row) for row in rows])

@app.get("/health")
def health():
    # Liveness, not dependency readiness.
    return {"status": "ok"}

@app.get("/api/kpis", response_model=KPIResult)
def kpis(response: Response, source: Literal["warehouse", "trino"] = "warehouse"):
    response.headers["Cache-Control"] = "no-store"
    try:
        return query(source)
    except Exception:
        log.exception("KPI backend failed: %s", source)
        raise HTTPException(503, "Analytics backend unavailable")

@app.get("/api/monthly")
def monthly(response: Response):
    response.headers["Cache-Control"] = "no-store"
    try:
        with closing(warehouse_connection()) as conn, closing(conn.cursor()) as cursor:
            cursor.execute("""SELECT clinic_id, encounter_month, total_invoices, total_billed,
                paid_amount, outstanding_amount FROM marts.mart_revenue_analysis
                ORDER BY encounter_month, clinic_id""")
            return [{"clinic_id": r[0], "encounter_month": r[1].isoformat(), "total_invoices": r[2],
                "total_billed": money(r[3]), "paid_amount": money(r[4]), "outstanding_amount": money(r[5])}
                for r in cursor.fetchall()]
    except Exception:
        log.exception("Monthly backend failed")
        raise HTTPException(503, "Analytics backend unavailable")

@app.get("/", include_in_schema=False)
def dashboard():
    return FileResponse(ROOT / "index.html")
