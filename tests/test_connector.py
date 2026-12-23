import json
from datetime import date
from pathlib import Path

import httpx
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from sap_procurement.classify import GroupClassifier
from sap_procurement.clean import clean, flatten, parse_sap_date
from sap_procurement.cli import run
from sap_procurement.client import SapClient, SapError
from sap_procurement.evaluate import evaluate
from sap_procurement.mock_sap import AS_OF, build_orders, create_app, running_mock, sap_date
from sap_procurement.store import read

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def sap():
    with running_mock() as url, httpx.Client(base_url=url) as http:
        yield http


@pytest.fixture(scope="module")
def db(sap, tmp_path_factory):
    path = tmp_path_factory.mktemp("db") / "procurement.db"
    run(SapClient(sap), path, AS_OF)
    return path


def fake_http(handler):
    return httpx.Client(base_url="http://sap", transport=httpx.MockTransport(handler))


def order(**changes):
    item = {
        "PurchaseOrder": "1", "PurchaseOrderItem": "00010", "PurchaseOrderItemText": "Hexagon bolt",
        "Material": "FA-1", "MaterialGroup": "FASTENER", "OrderQuantity": "500", "NetPriceAmount": "18.00",
        "NetPriceQuantity": "100", "DocumentCurrency": "EUR", "IsCompletelyDelivered": False,
        "to_ScheduleLine": {"results": [{"ScheduleLineDeliveryDate": sap_date(date(2026, 3, 1))}]},
    } | changes
    return {
        "PurchaseOrder": "1", "Supplier": "0000100012", "PurchaseOrderDate": sap_date(date(2026, 1, 5)),
        "to_PurchaseOrderItem": {"results": [item]},
    }


# --- reading from SAP ---------------------------------------------------------------

def test_reads_all_pages_without_gaps_or_doubles(sap):
    numbers = [o["PurchaseOrder"] for o in SapClient(sap).purchase_orders(page_size=37)]
    assert len(numbers) == len(set(numbers)) == 400


def test_limit_stops_early(sap):
    assert len(list(SapClient(sap).purchase_orders(page_size=50, limit=60))) == 60


def test_since_filter(sap):
    orders = list(SapClient(sap).purchase_orders(since="2026-06-01"))
    assert 0 < len(orders) < 400
    assert min(parse_sap_date(o["PurchaseOrderDate"]) for o in orders) >= pd.Timestamp("2026-06-01")


def test_retries_when_sap_is_busy():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(503) if len(calls) < 3 else httpx.Response(200, json={"d": {"results": []}})

    assert list(SapClient(fake_http(handler), wait=0).purchase_orders()) == []
    assert len(calls) == 3


def test_gives_up_after_the_last_retry():
    with pytest.raises(SapError, match="503"):
        list(SapClient(fake_http(lambda r: httpx.Response(503)), retries=2, wait=0).purchase_orders())


def test_api_key_is_sent_and_a_wrong_key_is_explained():
    with running_mock(create_app(api_key="secret")) as url, httpx.Client(base_url=url) as http:
        assert next(SapClient(http, api_key="secret").purchase_orders())
        with pytest.raises(SapError, match="SAP_API_KEY"):
            next(SapClient(http, api_key="wrong").purchase_orders())


# --- cleaning -----------------------------------------------------------------------

def test_every_planted_problem_is_found_and_nothing_else():
    orders, key = build_orders()
    _, rejected = clean(flatten(orders))
    found = {(r.po_number, r.po_item): r.reason for r in rejected.itertuples()}
    assert found == key


def test_price_unit_leading_zeros_and_dates():
    good, _ = clean(flatten([order()]))
    row = good.iloc[0]
    assert row["spend_eur"] == 90.0  # 500 pieces at 18.00 EUR per 100
    assert row["supplier"] == "100012"
    assert row["delivery_date"] == pd.Timestamp("2026-03-01")


def test_foreign_currency_is_converted():
    good, _ = clean(flatten([order(DocumentCurrency="USD")]))
    assert good.iloc[0]["spend_eur"] == 81.0


def test_deleted_and_double_lines_are_left_out():
    good, rejected = clean(flatten([order(), order()]))
    assert (len(good), len(rejected)) == (1, 0)
    good, rejected = clean(flatten([order(PurchasingDocumentDeletionCode="L")]))
    assert (len(good), len(rejected)) == (0, 0)


# --- AI classification --------------------------------------------------------------

def classifier(answer, confidence=1.01):
    """Confidence above 1 means: the model is never sure, so the LLM is always asked."""
    texts = ["copper wire", "steel bracket"]
    return GroupClassifier(confidence, lambda text: answer).fit(texts, ["COPPER", "CASTING"])


def test_llm_answer_is_used_when_the_model_is_unsure():
    result = classifier(json.dumps({"material_group": "INSULAT"})).predict(["mystery part"]).iloc[0]
    assert (result["material_group"], result["source"]) == ("INSULAT", "llm")


@pytest.mark.parametrize("answer", ["no idea", '{"material_group": "BANANA"}', "{}"])
def test_bad_llm_answers_go_to_a_person(answer):
    result = classifier(answer).predict(["mystery part"]).iloc[0]
    assert (result["material_group"], result["source"]) == ("REVIEW", "review")


def test_quality_on_unseen_hand_typed_texts():
    result = evaluate()
    assert result["texts"] == 56
    assert result["accuracy"] >= 0.95
    assert result["coverage"] >= 0.65


# --- storage, KPIs, dashboard -------------------------------------------------------

def test_overview_matches_pandas(db):
    items, overview = read(db, "SELECT * FROM po_item"), read(db, "SELECT * FROM v_overview").iloc[0]
    assert overview["spend_eur"] == pytest.approx(items["spend_eur"].sum())
    late = (items["delivered"] == 0) & (items["delivery_date"] < AS_OF.isoformat())
    assert overview["overdue_items"] == late.sum() > 0


def test_price_gap_by_hand(sap, tmp_path):
    from sap_procurement.store import save

    rows = [("A", 10, 100.0), ("B", 10, 120.0)]  # B costs 2 EUR more per piece, 10 pieces
    good = pd.DataFrame(rows, columns=["supplier", "quantity", "spend_eur"]).assign(
        material="M1", po_number=["1", "2"], po_item="10", item_text="x", delivered=True,
        order_date=pd.Timestamp("2026-01-01"), delivery_date=pd.Timestamp("2026-02-01"))
    save(tmp_path / "x.db", good, good.head(0), "2026-12-01")
    assert read(tmp_path / "x.db", "SELECT possible_saving_eur FROM v_price_gap").iloc[0, 0] == 20.0


def test_second_run_gives_the_same_data(sap, db):
    before = read(db, "SELECT COUNT(*) n, SUM(spend_eur) s FROM po_item")
    run(SapClient(sap), db, AS_OF)
    pd.testing.assert_frame_equal(before, read(db, "SELECT COUNT(*) n, SUM(spend_eur) s FROM po_item"))


def test_dashboard_opens_and_filters(db, monkeypatch):
    monkeypatch.setenv("PROCUREMENT_DB", str(db))
    app = AppTest.from_file(str(ROOT / "dashboard.py"), default_timeout=30).run()
    assert not app.exception
    everything = app.metric[1].value
    app.multiselect[0].select(app.multiselect[0].options[0]).run()
    assert not app.exception
    assert int(app.metric[1].value) < int(everything)
