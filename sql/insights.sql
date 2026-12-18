-- 1. Revenue, Refund/Cancel Rate, and AOV by Channel
SELECT
    COALESCE(json_extract(meta_json, '$.channel'), 'unknown') AS channel,
    currency,
    COUNT(*) AS total_orders,
    SUM(CASE WHEN status IN ('paid', 'fulfilled') THEN 1 ELSE 0 END) AS completed_orders,
    SUM(CASE WHEN status IN ('refunded', 'cancelled') THEN 1 ELSE 0 END) AS lost_orders,
    ROUND(
        SUM(CASE WHEN status IN ('paid', 'fulfilled') THEN amount_cents ELSE 0 END) / 100.0,
        2
    ) AS net_revenue_major,
    ROUND(
        AVG(CASE WHEN status IN ('paid', 'fulfilled') THEN amount_cents / 100.0 END),
        2
    ) AS avg_completed_order_value
FROM raw_orders
GROUP BY channel, currency
ORDER BY net_revenue_major DESC;

-- 2. Top Customers by Normalized Email and Spend
SELECT
    COALESCE(NULLIF(LOWER(TRIM(customer_email)), ''), '[missing_email]') AS customer_key,
    currency,
    COUNT(*) AS order_count,
    SUM(CASE WHEN status IN ('paid', 'fulfilled') THEN 1 ELSE 0 END) AS completed_orders,
    ROUND(
        SUM(CASE WHEN status IN ('paid', 'fulfilled') THEN amount_cents ELSE 0 END) / 100.0,
        2
    ) AS total_spent_major
FROM raw_orders
GROUP BY customer_key, currency
HAVING total_spent_major > 0 OR order_count > 1
ORDER BY total_spent_major DESC;

-- 3. Coupon Usage and Discounted Order Share
SELECT
    COALESCE(NULLIF(TRIM(json_extract(meta_json, '$.coupon')), ''), 'NO_COUPON') AS coupon_code,
    COUNT(*) AS orders_with_code,
    SUM(CASE WHEN status IN ('paid', 'fulfilled') THEN 1 ELSE 0 END) AS completed_orders,
    ROUND(
        SUM(CASE WHEN status IN ('paid', 'fulfilled') THEN amount_cents ELSE 0 END) / 100.0,
        2
    ) AS completed_revenue_major
FROM raw_orders
GROUP BY coupon_code
ORDER BY orders_with_code DESC;

-- 4. SKU / Line-Item Demand Across Orders
SELECT
    json_extract(item.value, '$.sku') AS sku,
    SUM(CAST(json_extract(item.value, '$.qty') AS INTEGER)) AS total_units,
    COUNT(DISTINCT o.order_id) AS orders_containing_sku
FROM raw_orders AS o
JOIN json_each(o.meta_json, '$.items') AS item
WHERE o.status IN ('paid', 'fulfilled')
GROUP BY sku
ORDER BY total_units DESC;

-- 5. 
