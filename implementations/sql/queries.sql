-- Reliability & SLA Audit Queries (fde-enterprise-cdc-webhook-sync)
SELECT sla_status, COUNT(*) AS requests, ROUND(AVG(latency_ms), 2) AS avg_latency_ms
FROM cdc_webhook_deliveries
GROUP BY sla_status
ORDER BY avg_latency_ms DESC;

SELECT event_lsn_key, MAX(latency_ms) AS peak_ms, MAX(retry_attempt) AS max_retries
FROM cdc_webhook_deliveries
GROUP BY event_lsn_key
ORDER BY peak_ms DESC;

SELECT circuit_state, COUNT(*) AS transitions
FROM cdc_webhook_deliveries
GROUP BY circuit_state;
