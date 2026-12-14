import os
from pathlib import Path
from fastapi import FastAPI, HTTPException
from trino.dbapi import connect

app = FastAPI(title="Synthetic Healthcare Analytics")
QUERY = Path(__file__).with_name("kpis.sql").read_text().strip().removesuffix(";")

@app.get("/kpis")
def kpis():
    conn = connect(host=os.getenv("TRINO_HOST", "localhost"), port=8080,
                   user="healthcare_api", request_timeout=15)
    cursor = conn.cursor()
    try:
        cursor.execute(QUERY)
        names = [col[0] for col in cursor.description]
        return [dict(zip(names, row)) for row in cursor.fetchall()]
    except Exception as exc:
        raise HTTPException(503, "Analytics backend unavailable") from exc
    finally:
        cursor.close()
        conn.close()
