-- Synthetic illustrative queries. Execution path: collector.execute -> collector.poll.
-- Cost dashboard: return daily aggregate spend to the partner UI.
SELECT usage_date, sku_name, sum(usage_quantity) AS total_dbu
FROM system.billing.usage
WHERE usage_date >= current_date() - INTERVAL 7 DAYS
GROUP BY usage_date, sku_name;

-- Reliability dashboard: customer-selected job, last 24 hours.
SELECT job_id, run_id, result_state, period_start_time, period_end_time
FROM system.lakeflow.job_run_timeline
WHERE job_id = :job_id AND period_start_time >= current_timestamp() - INTERVAL 1 DAY;

-- Optional incident diagnostics: inspected in the customer environment.
SELECT statement_id, statement_text, execution_status
FROM system.query.history
WHERE statement_id = :statement_id;

-- Optional impact display for one selected table.
SELECT source_table_full_name, target_table_full_name
FROM system.access.table_lineage
WHERE source_table_full_name = :table_name;

-- Metadata browser across catalogs the identity can see.
SELECT table_catalog, table_schema, table_name, comment
FROM system.information_schema.tables
WHERE table_catalog = :catalog;

-- Column browser inside the connection's current catalog.
SELECT table_name, column_name, data_type, comment
FROM information_schema.columns
WHERE table_schema = :schema_name;

-- Schema picker for the selected catalog (SQL metadata command, same execution path).
SHOW SCHEMAS IN IDENTIFIER(:catalog);

-- Column details and table properties shown beside a report's source table.
DESCRIBE TABLE EXTENDED IDENTIFIER(:table_name);
