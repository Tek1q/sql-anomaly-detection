CREATE TABLE measurements (
    sensor_id TEXT NOT NULL CHECK (typeof(sensor_id) = 'text' AND length(trim(sensor_id)) > 0),
    ts TEXT NOT NULL CHECK (
        datetime(ts, '+0 seconds') IS NOT NULL AND ts = datetime(ts, '+0 seconds')
    ),
    value REAL NOT NULL CHECK (
        typeof(value) = 'real' AND abs(value) <= 1000000 AND value = round(value, 2)
    ),
    is_anomaly INTEGER NOT NULL CHECK (is_anomaly IN (0,1)),
    PRIMARY KEY (sensor_id, ts)
) WITHOUT ROWID;

WITH RECURSIVE seq(i) AS (
    SELECT 1 UNION ALL SELECT i+1 FROM seq WHERE i<120
), samples AS (
    SELECT i,
           CASE (i-1)%8
               WHEN 0 THEN 20.00 WHEN 1 THEN 20.20
               WHEN 2 THEN 19.80 WHEN 3 THEN 20.10
               WHEN 4 THEN 19.90 WHEN 5 THEN 20.15
               WHEN 6 THEN 19.85 ELSE 20.00
           END AS baseline,
           CASE WHEN i=24 THEN 4.0 WHEN i=48 THEN -3.0
                WHEN i=72 THEN 1.0 WHEN i BETWEEN 97 AND 100 THEN 2.0
                ELSE 0.0 END AS injected
    FROM seq
)
INSERT INTO measurements
SELECT 'T-01', datetime('2026-01-01 09:00:00', printf('+%d minutes',i-1)),
       round(baseline+injected,2), (injected<>0)
FROM samples;
