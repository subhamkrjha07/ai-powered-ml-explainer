-- Analytical & Real-Time Feature Aggregation SQL Queries (MySQL 8.0+)
-- Demonstrates multi-table JOINs across Users, Accounts, Transactions, and Fraud_Flags.

-- 1. Real-time user & account behavioral aggregation prior to ML inference
SELECT
    u.user_id,
    u.full_name,
    u.home_city,
    u.home_country,
    u.home_lat,
    u.home_lon,
    u.kyc_tier,
    u.risk_segment,
    a.account_id,
    a.account_number,
    a.account_type,
    a.balance,
    a.daily_limit,
    a.status AS account_status,
    COALESCE(COUNT(t.transaction_id), 0) AS total_tx_30d,
    COALESCE(AVG(t.amount), 0) AS avg_amount_30d,
    COALESCE(STDDEV_POP(t.amount), 0) AS std_amount_30d,
    COALESCE(MAX(t.amount), 0) AS max_amount_30d,
    COALESCE(SUM(CASE WHEN t.created_at >= NOW() - INTERVAL 1 HOUR THEN 1 ELSE 0 END), 0) AS tx_count_1h,
    COALESCE(SUM(CASE WHEN t.created_at >= NOW() - INTERVAL 1 HOUR THEN t.amount ELSE 0 END), 0) AS tx_spend_1h,
    COALESCE(SUM(CASE WHEN t.created_at >= NOW() - INTERVAL 24 HOUR THEN 1 ELSE 0 END), 0) AS tx_count_24h,
    COALESCE(SUM(CASE WHEN t.created_at >= NOW() - INTERVAL 24 HOUR THEN t.amount ELSE 0 END), 0) AS tx_spend_24h,
    COALESCE(COUNT(DISTINCT CASE WHEN t.created_at >= NOW() - INTERVAL 24 HOUR THEN t.location_country END), 0) AS distinct_countries_24h,
    COALESCE(COUNT(DISTINCT CASE WHEN t.created_at >= NOW() - INTERVAL 7 DAY THEN t.device_fingerprint END), 0) AS distinct_devices_7d,
    COALESCE(COUNT(ff.flag_id), 0) AS prior_flags_30d,
    COALESCE(SUM(CASE WHEN ff.review_status = 'CONFIRMED_FRAUD' THEN 1 ELSE 0 END), 0) AS confirmed_fraud_count,
    MAX(t.created_at) AS last_tx_at,
    (
        SELECT CONCAT(lt.location_city, ', ', lt.location_country)
        FROM Transactions lt
        WHERE lt.account_id = a.account_id
        ORDER BY lt.created_at DESC, lt.transaction_id DESC
        LIMIT 1
    ) AS last_tx_location
FROM Accounts a
INNER JOIN Users u
    ON u.user_id = a.user_id
LEFT JOIN Transactions t
    ON t.account_id = a.account_id
    AND t.created_at >= NOW() - INTERVAL 30 DAY
LEFT JOIN Fraud_Flags ff
    ON ff.transaction_id = t.transaction_id
WHERE a.account_id = %s
GROUP BY
    u.user_id, u.full_name, u.home_city, u.home_country, u.home_lat, u.home_lon,
    u.kyc_tier, u.risk_segment,
    a.account_id, a.account_number, a.account_type, a.balance, a.daily_limit, a.status;

-- 2. Live Transaction Feed with User, Account, and Flag Details
SELECT
    t.transaction_id,
    t.transaction_ref,
    t.amount,
    t.currency,
    t.merchant_name,
    t.merchant_category,
    t.channel,
    t.location_city,
    t.location_country,
    t.status,
    t.fraud_probability,
    t.inference_ms,
    t.created_at,
    a.account_id,
    a.account_number,
    a.account_type,
    u.user_id,
    u.full_name,
    u.home_city,
    u.home_country,
    u.risk_segment,
    ff.flag_id,
    ff.decision AS flag_decision,
    ff.trigger_reasons,
    ff.review_status
FROM Transactions t
INNER JOIN Accounts a ON a.account_id = t.account_id
INNER JOIN Users u ON u.user_id = a.user_id
LEFT JOIN Fraud_Flags ff ON ff.transaction_id = t.transaction_id
ORDER BY t.created_at DESC, t.transaction_id DESC
LIMIT %s;

-- 3. Hourly / Time-Bucketed Fraud Trends for Dashboard Charts
SELECT
    DATE_FORMAT(t.created_at, '%Y-%m-%d %H:00') AS time_bucket,
    COUNT(*) AS total_count,
    SUM(CASE WHEN t.status = 'APPROVED' THEN 1 ELSE 0 END) AS approved_count,
    SUM(CASE WHEN t.status = 'FLAGGED' THEN 1 ELSE 0 END) AS flagged_count,
    SUM(CASE WHEN t.status = 'BLOCKED' THEN 1 ELSE 0 END) AS blocked_count,
    ROUND(AVG(t.fraud_probability) * 100, 2) AS avg_risk_pct,
    ROUND(SUM(CASE WHEN t.status IN ('FLAGGED', 'BLOCKED') THEN t.amount ELSE 0 END), 2) AS exposure_amount
FROM Transactions t
WHERE t.created_at >= NOW() - INTERVAL 24 HOUR
GROUP BY DATE_FORMAT(t.created_at, '%Y-%m-%d %H:00')
ORDER BY time_bucket ASC;
