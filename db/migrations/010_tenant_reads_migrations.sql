-- 010: let workspace-scoped sessions read which migrations are applied (the dashboard's
-- pipeline counts show it). Platform bookkeeping only; no workspace data.
GRANT SELECT ON schema_migrations TO app_tenant;
DROP POLICY IF EXISTS readable ON schema_migrations;
CREATE POLICY readable ON schema_migrations FOR SELECT TO app_tenant USING (true);

INSERT INTO schema_migrations (filename) VALUES ('010_tenant_reads_migrations.sql') ON CONFLICT DO NOTHING;
