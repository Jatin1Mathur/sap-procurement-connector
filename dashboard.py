"""Procurement dashboard. Start with: streamlit run dashboard.py"""

import os
from pathlib import Path

import altair as alt
import streamlit as st

from sap_procurement.catalog import MATERIAL_GROUPS
from sap_procurement.store import read

DB = Path(os.environ.get("PROCUREMENT_DB", "output/procurement.db"))
BLUE = "#257de0"

st.set_page_config(page_title="Procurement dashboard", layout="wide")
st.title("Procurement dashboard")
if not DB.exists():
    st.info("No data yet. Run `sap-sync --source mock` first.")
    st.stop()

items = read(DB, "SELECT * FROM po_item")
items["group_name"] = items["material_group"].map(MATERIAL_GROUPS).fillna(items["material_group"])
as_of = read(DB, "SELECT as_of FROM run")["as_of"][0]
st.caption(f"Data as of {as_of}. All amounts in EUR.")

left, right = st.columns(2)
groups = left.multiselect("Material group", sorted(items["group_name"].unique()), placeholder="All")
suppliers = right.multiselect("Supplier", sorted(items["supplier"].unique()), placeholder="All")
view = items
if groups:
    view = view[view["group_name"].isin(groups)]
if suppliers:
    view = view[view["supplier"].isin(suppliers)]
if view.empty:
    st.warning("No orders match these filters.")
    st.stop()

overdue = read(DB, "SELECT * FROM v_overdue").merge(view[["po_number", "po_item"]])
total = view["spend_eur"].sum()
free_text = view.loc[view["material"] == "", "spend_eur"].sum() / total
tiles = st.columns(4)
tiles[0].metric("Spend", f"{total / 1e6:.2f} M EUR")
tiles[1].metric("Purchase orders", f"{view['po_number'].nunique():,}")
tiles[2].metric("Overdue items", f"{len(overdue):,}", help="Delivery date has passed, not fully delivered")
tiles[3].metric("Free-text spend", f"{free_text:.0%}", help="Ordered without a material number")


def bars(frame, column, title):
    data = frame.groupby(column, as_index=False)["spend_eur"].sum().nlargest(10, "spend_eur")
    chart = alt.Chart(data).mark_bar(color=BLUE, cornerRadiusEnd=4, height={"band": 0.65})
    return chart.encode(
        x=alt.X("spend_eur:Q", title="Spend (EUR)", axis=alt.Axis(format="~s", tickCount=5)),
        y=alt.Y(f"{column}:N", sort="-x", title=None, axis=alt.Axis(labelLimit=220)),
        tooltip=[alt.Tooltip(f"{column}:N", title=title), alt.Tooltip("spend_eur:Q", format=",.0f", title="EUR")],
    ).properties(height=300)


left, right = st.columns(2)
left.subheader("Spend by material group")
left.altair_chart(bars(view, "group_name", "Group"), width="stretch")
right.subheader("Top 10 suppliers by spend")
right.altair_chart(bars(view, "supplier", "Supplier"), width="stretch")

todo, prices, review, errors = st.tabs(["Overdue items", "Price differences", "Material groups to check", "Rejected data"])
todo.dataframe(overdue, hide_index=True, width="stretch")
prices.caption("Same material, different suppliers. Possible saving if every order had the lowest average price. All orders, filters do not apply.")
prices.dataframe(read(DB, "SELECT * FROM v_price_gap"), hide_index=True, width="stretch")
review.caption("Hand-typed lines. 'review' means the system was not sure and a person has to choose.")
review.dataframe(
    view.loc[view["group_source"] != "sap", ["po_number", "po_item", "item_text", "group_name", "group_source"]],
    hide_index=True, width="stretch",
)
errors.caption("Lines that failed a data check. They are not part of any number above. All orders, filters do not apply.")
errors.dataframe(
    read(DB, "SELECT po_number, po_item, supplier, item_text, quantity, price, currency, reason FROM rejected_item"),
    hide_index=True, width="stretch",
)
