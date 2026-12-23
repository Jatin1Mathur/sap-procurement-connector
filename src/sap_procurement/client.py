"""Client for the SAP S/4HANA purchase order API (OData V2).

The same code talks to SAP's public sandbox and to the local mock, because both answer
in the same format. Only the base URL and the API key are different.
"""

import time
from collections.abc import Iterator

import httpx

SANDBOX_URL = "https://sandbox.api.sap.com/s4hanacloud"
SERVICE = "/sap/opu/odata/sap/API_PURCHASEORDER_PROCESS_SRV"
RETRY_STATUS = {429, 500, 502, 503, 504}


class SapError(RuntimeError):
    """SAP answered with an error that a retry cannot fix."""


class SapClient:
    def __init__(self, http: httpx.Client, api_key: str | None = None, retries: int = 3, wait: float = 0.5):
        self.http = http
        self.headers = {"Accept": "application/json"}
        if api_key:
            self.headers["APIKey"] = api_key
        self.retries = retries
        self.wait = wait

    def _get(self, path: str, params: dict) -> dict:
        for attempt in range(self.retries + 1):
            response = self.http.get(path, params=params, headers=self.headers)
            if response.status_code in RETRY_STATUS and attempt < self.retries:
                time.sleep(self.wait * 2**attempt)  # wait longer after every failed try
                continue
            if response.status_code == 401:
                raise SapError("SAP refused the API key (401). Check SAP_API_KEY.")
            if response.is_error:
                raise SapError(f"SAP answered {response.status_code}: {response.text[:200]}")
            return response.json()
        raise AssertionError("unreachable")

    def purchase_orders(
        self, since: str | None = None, page_size: int = 50, limit: int | None = None
    ) -> Iterator[dict]:
        """Yield purchase orders with their items and schedule lines, page by page.

        since: only orders from this date on, e.g. "2026-01-01"
        """
        params = {
            "$expand": "to_PurchaseOrderItem,to_PurchaseOrderItem/to_ScheduleLine",
            "$orderby": "PurchaseOrder",  # without a fixed order, pages could overlap
            "$format": "json",
        }
        if since:
            params["$filter"] = f"PurchaseOrderDate ge datetime'{since}T00:00:00'"
        skip = 0
        while True:
            top = page_size if limit is None else min(page_size, limit - skip)
            if top <= 0:
                return
            data = self._get(f"{SERVICE}/A_PurchaseOrder", params | {"$top": top, "$skip": skip})
            rows = data["d"]["results"]  # OData V2 always wraps lists in d.results
            yield from rows
            if len(rows) < top:
                return
            skip += len(rows)
