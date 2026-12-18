-- 1. Gross vs. Return/Adjustment Impact by Country (Positive Sales Only)
SELECT
    country,
    COUNT(*) AS valid_line_items,
    COUNT(DISTINCT invoice_no) AS unique_invoices,
    COUNT(DISTINCT customer_id) AS known_customers,
    SUM(quantity) AS total_units_sold,
    ROUND(SUM(quantity * unit_price), 2) AS valid_gross_revenue,
    ROUND(AVG(quantity * unit_price), 2) AS avg_line_value
FROM raw_retail_transactions
WHERE quantity > 0 AND unit_price > 0
GROUP BY country
ORDER BY valid_gross_revenue DESC
LIMIT 10;

-- 2. Data Quality & Anomaly Breakdown (Returns, Zero/Negative Prices, Missing Customers)
SELECT
    CASE
        WHEN quantity <= 0 AND unit_price <= 0 THEN 'non_positive_qty_and_price'
        WHEN quantity <= 0 THEN 'negative_or_zero_qty_return_cancel'
        WHEN unit_price <= 0 THEN 'zero_or_negative_unit_price'
        WHEN customer_id IS NULL THEN 'valid_sale_guest_or_missing_customer'
        ELSE 'valid_sale_known_customer'
    END AS record_bucket,
    COUNT(*) AS line_count,
    ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM raw_retail_transactions), 2) AS pct_of_rows,
    ROUND(SUM(quantity * unit_price), 2) AS raw_line_total_sum
FROM raw_retail_transactions
GROUP BY record_bucket
ORDER BY line_count DESC;

-- 3. Top Stock Codes by Valid Revenue
SELECT
    stock_code,
    MAX(COALESCE(description, '[NO_DESCRIPTION]')) AS sample_description,
    SUM(quantity) AS units_sold,
    COUNT(DISTINCT invoice_no) AS invoices_count,
    ROUND(SUM(quantity * unit_price), 2) AS gross_revenue
FROM raw_retail_transactions
WHERE quantity > 0 AND unit_price > 0
GROUP BY stock_code
ORDER BY gross_revenue DESC
LIMIT 10;

-- 4. Monthly Sales Trend (Valid Transactions)
SELECT
    SUBSTR(invoice_date, 1, 7) AS year_month,
    COUNT(DISTINCT invoice_no) AS invoices_count,
    COUNT(DISTINCT customer_id) AS active_customers,
    SUM(quantity) AS units_sold,
    ROUND(SUM(quantity * unit_price), 2) AS gross_revenue
FROM raw_retail_transactions
WHERE quantity > 0 AND unit_price > 0
GROUP BY year_month
ORDER BY year_month;
