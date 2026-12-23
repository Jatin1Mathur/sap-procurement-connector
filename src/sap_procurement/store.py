"""Store the clean data in SQLite and create the KPI views."""

import sqlite3
from pathlib import Path

import pandas as pd

VIEWS = Path(__file__).resolve().parents[2] / "sql" / "kpi_views.sql"


def save(db: Path | str, good: pd.DataFrame, rejected: pd.DataFrame, as_of: str) -> None:
    good, rejected = good.copy(), rejected.copy()
    for frame in (good, rejected):
        for column in ("order_date", "delivery_date"):
            frame[column] = pd.to_datetime(frame[column]).dt.strftime("%Y-%m-%d")
    Path(db).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db)
    try:
        # Full reload: running the sync twice gives the same result, never double rows
        good.to_sql("po_item", con, if_exists="replace", index=False)
        rejected.to_sql("rejected_item", con, if_exists="replace", index=False)
        pd.DataFrame({"as_of": [as_of]}).to_sql("run", con, if_exists="replace", index=False)
        con.executescript(VIEWS.read_text())
        con.commit()
    finally:
        con.close()


def read(db: Path | str, query: str) -> pd.DataFrame:
    con = sqlite3.connect(db)
    try:
        return pd.read_sql(query, con)
    finally:
        con.close()
