"""Command line: read from SAP, clean, classify, store."""

import argparse
import os
from datetime import date
from pathlib import Path

import httpx

from .classify import REVIEW, GroupClassifier, ollama_ask
from .clean import clean, flatten
from .client import SANDBOX_URL, SapClient, SapError
from .mock_sap import AS_OF, running_mock
from .store import read, save


def fill_groups(good, classifier: GroupClassifier):
    """Fill missing material groups and remember where each group came from."""
    missing = good["material_group"] == ""
    good["group_source"] = "sap"
    known = good[~missing]
    if missing.any() and known["material_group"].nunique() >= 2:
        result = classifier.fit(known["item_text"], known["material_group"]).predict(good.loc[missing, "item_text"])
        good.loc[missing, "material_group"] = result["material_group"].to_numpy()
        good.loc[missing, "group_source"] = result["source"].to_numpy()
    elif missing.any():
        good.loc[missing, ["material_group", "group_source"]] = [REVIEW, "review"]
    return good


def run(client: SapClient, db: Path, as_of: date, since=None, limit=None, ask_llm=None) -> dict:
    orders = list(client.purchase_orders(since=since, limit=limit))
    if not orders:
        raise SystemExit("SAP returned no purchase orders for this selection.")
    good, rejected = clean(flatten(orders))
    good = fill_groups(good, GroupClassifier(ask_llm=ask_llm))
    save(db, good, rejected, as_of.isoformat())
    return {
        "orders": len(orders),
        "good items": len(good),
        "rejected items": len(rejected),
        "groups suggested": int(good["group_source"].isin(["model", "llm"]).sum()),
        "groups to review": int((good["group_source"] == "review").sum()),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=["mock", "sandbox"], default="mock")
    parser.add_argument("--since", help="only orders from this date on, e.g. 2026-01-01")
    parser.add_argument("--limit", type=int, help="read at most this many orders")
    parser.add_argument("--llm", metavar="MODEL", help="use this Ollama model for unclear lines, e.g. llama3.2")
    parser.add_argument("--db", type=Path, default=Path("output/procurement.db"))
    args = parser.parse_args()

    llm = ollama_ask(args.llm) if args.llm else None
    if args.source == "mock":
        with running_mock() as url, httpx.Client(base_url=url, timeout=60) as http:
            report(run(SapClient(http), args.db, AS_OF, args.since, args.limit, llm), args.db)
        return
    key = os.environ.get("SAP_API_KEY")
    if not key:
        raise SystemExit("Set SAP_API_KEY first (free key from https://api.sap.com).")
    with httpx.Client(base_url=SANDBOX_URL, timeout=60) as http:
        try:
            result = run(SapClient(http, api_key=key), args.db, date.today(), args.since, args.limit, llm)
        except (SapError, httpx.TransportError) as error:
            raise SystemExit(f"Could not read from SAP: {error}") from error
    report(result, args.db)


def report(result: dict, db: Path) -> None:
    for name, value in result.items():
        print(f"{name:>17}: {value:,}")
    print("\nKPIs")
    for name, value in read(db, "SELECT * FROM v_overview").iloc[0].items():
        print(f"{name:>20}: {value:,.0f}")
    print(f"\nSaved to {db}. Open the dashboard with: streamlit run dashboard.py")


if __name__ == "__main__":
    main()
