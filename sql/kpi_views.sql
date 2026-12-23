-- KPI definitions live here, once. The dashboard and the tests only read these views.

DROP VIEW IF EXISTS v_overview;
CREATE VIEW v_overview AS
SELECT
    ROUND(SUM(spend_eur), 2)                                              AS spend_eur,
    COUNT(DISTINCT po_number)                                             AS orders,
    COUNT(DISTINCT supplier)                                              AS suppliers,
    ROUND(100.0 * SUM(CASE WHEN material = '' THEN spend_eur END) / SUM(spend_eur), 1)
                                                                          AS free_text_spend_pct,
    SUM(CASE WHEN delivered = 0 AND delivery_date < (SELECT as_of FROM run) THEN 1 ELSE 0 END)
                                                                          AS overdue_items
FROM po_item;

DROP VIEW IF EXISTS v_overdue;
CREATE VIEW v_overdue AS
SELECT po_number, po_item, supplier, item_text, delivery_date, spend_eur,
       CAST(julianday((SELECT as_of FROM run)) - julianday(delivery_date) AS INTEGER) AS days_late
FROM po_item
WHERE delivered = 0 AND delivery_date < (SELECT as_of FROM run)
ORDER BY days_late DESC;

-- Same material, different price: what would we save if every order had the price
-- of the cheapest supplier (average price per supplier, at least 2 suppliers)?
DROP VIEW IF EXISTS v_price_gap;
CREATE VIEW v_price_gap AS
WITH per_supplier AS (
    SELECT material, supplier, SUM(quantity) AS qty, SUM(spend_eur) / SUM(quantity) AS avg_price
    FROM po_item
    WHERE material <> ''
    GROUP BY material, supplier
), best AS (
    SELECT material, MIN(avg_price) AS best_price, COUNT(*) AS suppliers
    FROM per_supplier
    GROUP BY material
    HAVING COUNT(*) >= 2
)
SELECT p.material,
       b.suppliers,
       ROUND(b.best_price, 4)                               AS best_price_eur,
       ROUND(MAX(p.avg_price), 4)                           AS highest_price_eur,
       ROUND(SUM((p.avg_price - b.best_price) * p.qty), 2)  AS possible_saving_eur
FROM per_supplier p
JOIN best b USING (material)
GROUP BY p.material
ORDER BY possible_saving_eur DESC;
