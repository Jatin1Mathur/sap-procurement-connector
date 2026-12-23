"""Turn the nested SAP answer into one clean table, one row per order item."""

import re

import pandas as pd

# Fixed example rates. A real system would read them from SAP (table TCURR).
EUR_RATE = {"EUR": 1.0, "USD": 0.90, "CHF": 1.05}


def parse_sap_date(value: str | None) -> pd.Timestamp:
    """'/Date(1764547200000)/' -> 2025-12-01"""
    match = re.search(r"-?\d+", value or "")
    return pd.to_datetime(int(match[0]), unit="ms") if match else pd.NaT


def flatten(orders: list[dict]) -> pd.DataFrame:
    rows = []
    for order in orders:
        for item in (order.get("to_PurchaseOrderItem") or {}).get("results", []):
            lines = (item.get("to_ScheduleLine") or {}).get("results", [])
            dates = [parse_sap_date(line.get("ScheduleLineDeliveryDate")) for line in lines]
            dates = [d for d in dates if not pd.isna(d)]
            rows.append(
                {
                    "po_number": order["PurchaseOrder"],
                    "po_item": item["PurchaseOrderItem"],
                    # remove leading zeros, so 0000100012 and 100012 are the same supplier
                    "supplier": (order.get("Supplier") or "").lstrip("0"),
                    "order_date": parse_sap_date(order.get("PurchaseOrderDate")),
                    "delivery_date": max(dates) if dates else pd.NaT,
                    "item_text": (item.get("PurchaseOrderItemText") or "").strip(),
                    "material": item.get("Material") or "",
                    "material_group": item.get("MaterialGroup") or "",
                    "plant": item.get("Plant") or "",
                    "quantity": item.get("OrderQuantity"),
                    "price": item.get("NetPriceAmount"),
                    "price_unit": item.get("NetPriceQuantity"),
                    "currency": item.get("DocumentCurrency") or "",
                    "delivered": bool(item.get("IsCompletelyDelivered")),
                    "deleted": bool(item.get("PurchasingDocumentDeletionCode")),
                }
            )
    df = pd.DataFrame(rows)
    for column in ("quantity", "price", "price_unit"):
        df[column] = pd.to_numeric(df[column], errors="coerce")
    return df


def clean(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (good rows, rejected rows with a reason)."""
    df = df[~df["deleted"]].drop_duplicates(["po_number", "po_item"]).copy()
    rules = {
        "NO_SUPPLIER": df["supplier"] == "",
        "BAD_QUANTITY": ~(df["quantity"] > 0),
        "BAD_PRICE": ~((df["price"] > 0) & (df["price_unit"] > 0)),
        "UNKNOWN_CURRENCY": ~df["currency"].isin(EUR_RATE),
        "DELIVERY_BEFORE_ORDER": df["delivery_date"] < df["order_date"],
    }
    df["reason"] = ""
    for code, broken in rules.items():
        df.loc[broken & (df["reason"] == ""), "reason"] = code
    rejected = df[df["reason"] != ""].copy()
    good = df[df["reason"] == ""].drop(columns=["reason", "deleted"]).copy()
    # The SAP price is per price unit, for example 18.00 EUR per 100 bolts
    rate = good["currency"].map(EUR_RATE).astype(float)  # float also when no row is left
    good["unit_price_eur"] = good["price"] / good["price_unit"] * rate
    good["spend_eur"] = (good["unit_price_eur"] * good["quantity"]).round(2)
    return good, rejected
