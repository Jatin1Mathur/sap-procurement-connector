# SAP Procurement Connector

Reads purchase orders from the **SAP S/4HANA purchase order API (OData)**, cleans them, sorts
hand-typed lines into material groups with AI, and shows the result in a procurement dashboard.

![Dashboard with spend, overdue items and top suppliers](docs/dashboard.png)

```
SAP S/4HANA API ──► read ──► clean ──► AI material groups ──► SQLite + SQL views ──► dashboard
(sandbox or mock)  paging,   5 checks,  model, then LLM,       KPI definitions        Streamlit
                   retries   EUR        then a person
```

The screenshot shows **invented data** from the local mock. It is not a real company's spend.

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
sap-sync --source mock          # no SAP account needed
streamlit run dashboard.py
pytest -q                       # 19 tests
```

### With the real SAP sandbox

1. Log in at [api.sap.com](https://api.sap.com) (free), open the *Purchase Order* API
   (`API_PURCHASEORDER_PROCESS_SRV`) and copy your key from **Show API Key**.
2. `export SAP_API_KEY=...` (Windows PowerShell: `$env:SAP_API_KEY="..."`). Never commit the key.
3. `sap-sync --source sandbox --limit 100`

### With a local LLM for unclear lines

`ollama pull llama3.2`, then `sap-sync --source mock --llm llama3.2`. No text leaves your computer.

## What it does

**Read.** `client.py` loads orders with their items and delivery dates page by page and tries again
when SAP is busy. The mock and the sandbox use the same code; only URL and key differ.

**Clean.** `clean.py` handles what makes SAP data hard to use:

| In SAP | What the code does |
|---|---|
| Supplier `0000100012` or `100012` | removes leading zeros, so it is one supplier |
| Price 18.00 per **100** pieces | divides by the price unit |
| Dates as `/Date(1764547200000)/` | converts them |
| EUR, USD, CHF | converts to EUR (fixed example rates) |
| Deleted lines | leaves them out |

Lines with no supplier, no quantity, no price, an unknown currency or a delivery date before the
order date are **rejected with a reason**, not silently dropped.

**Sort with AI.** Buyers often type lines by hand (`insul. paper roll 0,08`, `Kupferlitze flexibel`),
without a material group. A text model learns from the lines that have one. If it is unsure, a local
LLM may choose, but only from the allowed groups. If that fails too, a person decides.

**Report.** Each KPI is defined once, in [`sql/kpi_views.sql`](sql/kpi_views.sql).

## How good are the AI groups?

`python -m sap_procurement.evaluate` tests the model on 56 hand-typed style texts (English and
German) that it has never seen:

| Minimum confidence | Answered | Correct of these |
|---|---|---|
| 0.0 | 56 of 56 | 95% |
| **0.4 (used)** | **40 of 56 (71%)** | **100%** |
| 0.5 | 32 of 56 | 100% |

The other 16 go to the LLM or to a person. The texts are invented and the set is small, so real
order texts would score lower.

## Limits

- Developed against the mock. Sandbox status: _not tested yet_
- Exchange rates are fixed examples; a real system would read them from SAP.
- Read only. It never writes to SAP.
- Every run reloads everything. That is fine for some thousand orders, not for millions.

## How it was built

The first version was written with an AI assistant (Claude).

## License

MIT
