"""A local stand-in for the SAP purchase order API, so everything runs without an SAP account.

It uses SAP's entity and field names, the OData V2 answer format, paging, $filter and $expand.
The data is invented. Some lines have planted problems, listed in the answer key that
build_orders() returns, so tests can check that the cleaning step finds each one.
"""

import random
import re
import socket
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta

import uvicorn
from fastapi import FastAPI, HTTPException, Request

from .catalog import CATALOG
from .client import SERVICE

AS_OF = date(2026, 12, 1)  # the "today" of the invented data
SUPPLIERS = [f"{100000 + n}" for n in range(1, 25)]
PLANTED = ["NO_SUPPLIER", "BAD_QUANTITY", "BAD_PRICE", "UNKNOWN_CURRENCY", "DELIVERY_BEFORE_ORDER"]


def sap_date(d: date) -> str:
    ms = int(datetime(d.year, d.month, d.day, tzinfo=UTC).timestamp() * 1000)
    return f"/Date({ms})/"


def build_orders(n: int = 400, seed: int = 7) -> tuple[list[dict], dict[tuple[str, str], str]]:
    """Return (orders in SAP format, answer key of planted problems by order and item)."""
    rng = random.Random(seed)
    home = {g: rng.sample(SUPPLIERS, 6) for g in CATALOG}  # each group has six usual suppliers
    level = {s: rng.uniform(0.92, 1.12) for s in SUPPLIERS}  # some suppliers are more expensive
    orders, key = [], {}
    for i in range(n):
        number = str(4500000001 + i)
        group = rng.choice(list(CATALOG))
        supplier = rng.choice(home[group])
        ordered = AS_OF - timedelta(days=rng.randint(3, 330))
        currency = rng.choices(["EUR", "USD", "CHF"], [85, 10, 5])[0]
        items = []
        for pos in range(1, rng.randint(1, 4) + 1):
            material, price, unit, texts = rng.choice(CATALOG[group])
            free_text = rng.random() < 0.22  # typed by hand: no material number, no group
            delivery = ordered + timedelta(days=rng.randint(14, 90))
            done = delivery < AS_OF and rng.random() < 0.9
            quantity = rng.randint(1, 40) * (100 if unit == 100 else 1)
            item = {
                "PurchaseOrder": number,
                "PurchaseOrderItem": str(pos * 10).zfill(5),
                "PurchaseOrderItemText": rng.choice(texts[1:]) if free_text else texts[0],
                "Material": "" if free_text else material,
                "MaterialGroup": "" if free_text else group,
                "Plant": rng.choice(["1010", "1020", "2010"]),
                "OrderQuantity": str(quantity),  # SAP sends decimals as text
                "NetPriceAmount": f"{price * level[supplier] * rng.uniform(0.97, 1.05):.2f}",
                "NetPriceQuantity": str(unit),
                "DocumentCurrency": currency,
                "IsCompletelyDelivered": done,
                "PurchasingDocumentDeletionCode": "L" if rng.random() < 0.02 else "",
                "to_ScheduleLine": {"results": [{"ScheduleLineDeliveryDate": sap_date(delivery)}]},
            }
            items.append(item)
        # SAP stores supplier numbers with leading zeros; some interfaces cut them off
        header = {
            "PurchaseOrder": number,
            "Supplier": supplier.zfill(10) if rng.random() < 0.5 else supplier,
            "PurchaseOrderDate": sap_date(ordered),
            "to_PurchaseOrderItem": {"results": items},
        }
        if i % 25 == 24:  # plant one problem in every 25th order
            code = PLANTED[(i // 25) % len(PLANTED)]
            bad = items[0]
            bad["PurchasingDocumentDeletionCode"] = ""
            if code == "NO_SUPPLIER":
                header["Supplier"] = ""
            elif code == "BAD_QUANTITY":
                bad["OrderQuantity"] = "0"
            elif code == "BAD_PRICE":
                bad["NetPriceAmount"] = "0.00"
            elif code == "UNKNOWN_CURRENCY":
                bad["DocumentCurrency"] = "XXX"
            else:
                bad["to_ScheduleLine"]["results"][0]["ScheduleLineDeliveryDate"] = sap_date(ordered - timedelta(5))
            affected = items if code == "NO_SUPPLIER" else [bad]
            for item in affected:
                if not item["PurchasingDocumentDeletionCode"]:
                    key[(number, item["PurchaseOrderItem"])] = code
        orders.append(header)
    return orders, key


def create_app(orders: list[dict] | None = None, api_key: str | None = None) -> FastAPI:
    app = FastAPI(title="SAP purchase order API (mock)")
    data = orders if orders is not None else build_orders()[0]

    @app.get(f"{SERVICE}/A_PurchaseOrder")
    def purchase_orders(request: Request):
        if api_key and request.headers.get("APIKey") != api_key:
            raise HTTPException(401, "invalid API key")
        q = request.query_params
        rows = sorted(data, key=lambda o: o["PurchaseOrder"])
        if text := q.get("$filter"):
            match = re.fullmatch(r"PurchaseOrderDate ge datetime'(\d{4}-\d\d-\d\d)T00:00:00'", text)
            if not match:
                raise HTTPException(400, "the mock knows only the filter PurchaseOrderDate ge datetime'...'")
            start = int(sap_date(date.fromisoformat(match[1]))[6:-2])
            rows = [o for o in rows if int(o["PurchaseOrderDate"][6:-2]) >= start]
        skip, top = int(q.get("$skip", 0)), int(q.get("$top", 1000))
        rows = rows[skip : skip + top]
        if "to_PurchaseOrderItem" not in q.get("$expand", ""):
            rows = [{k: v for k, v in o.items() if k != "to_PurchaseOrderItem"} for o in rows]
        return {"d": {"results": rows}}

    return app


@contextmanager
def running_mock(app: FastAPI | None = None) -> Iterator[str]:
    """Start the mock on a free local port and return its URL. Calls go over real HTTP."""
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    server = uvicorn.Server(uvicorn.Config(app or create_app(), log_level="error"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.02)
    try:
        yield f"http://127.0.0.1:{sock.getsockname()[1]}"
    finally:
        server.should_exit = True
        thread.join(timeout=5)
