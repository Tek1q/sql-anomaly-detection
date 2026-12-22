-- :delta — порог абсолютного изменения температуры в градусах Цельсия.
-- :k — порог модуля z-оценки по 12 предыдущим измерениям.
WITH readings AS (
    SELECT sensor_id, ts, value, is_anomaly, CAST(round(value * 100) AS INTEGER) AS cents
    FROM measurements
), history AS (
    SELECT sensor_id, ts, value, is_anomaly, cents,
           row_number() OVER series AS i,
           lag(value) OVER series AS prev,
           count(*) OVER past AS n,
           sum(cents) OVER past AS total,
           sum(cents * cents) OVER past AS total_sq
    FROM readings
    WINDOW series AS (PARTITION BY sensor_id ORDER BY ts),
           past AS (series ROWS BETWEEN 12 PRECEDING AND 1 PRECEDING)
), features AS (
    SELECT *, round(abs(value - prev), 2) AS jump,
           n * total_sq - total * total AS spread,
           abs(n * cents - total) AS deviation
    FROM history
)
SELECT sensor_id, ts, i, value, is_anomaly, n, prev,
       total / (100.0 * n) AS mu,
       spread / (10000.0 * n * n) AS variance, jump,
       CASE WHEN n < 12 THEN NULL WHEN jump >= :delta THEN 1 ELSE 0 END AS flag_lag,
       CASE WHEN n < 12 OR spread = 0 THEN NULL
            WHEN deviation / sqrt(spread) >= :k THEN 1
            ELSE 0 END AS flag_z
FROM features
ORDER BY sensor_id, ts;
