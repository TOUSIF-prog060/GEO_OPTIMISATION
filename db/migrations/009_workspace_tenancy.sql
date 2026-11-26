-- 009: one database, many workspaces (production plan, phase P1b).
--
-- Every data table gets a workspace_id. Isolation is enforced by Postgres itself:
--
--   * The app connects as `postgres` (needed for accounts and migrations), then, once a
--     request's workspace and role are known, switches to the restricted role `app_tenant`
--     and sets `app.workspace_id`. `app_tenant` cannot bypass row-level security, so every
--     query sees and writes only rows of that workspace, even a query that forgets to filter.
--   * workspace_id defaults to the current setting, so existing INSERTs need no change. With
--     no workspace set the default is NULL and the NOT NULL constraint rejects the write.
--   * Keys that were unique across the whole database (brand name, prompt id, domain,
--     product id, fact id) become unique per workspace.
--
-- Existing rows all belong to the Sephora India pilot; they are moved into one workspace,
-- created here when none exists. The knowledge base (GEO guidance documents) is shared
-- platform content, readable by every workspace.

-- 1. The restricted role used for workspace-scoped work.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_tenant') THEN
        CREATE ROLE app_tenant NOLOGIN NOINHERIT NOBYPASSRLS;
    END IF;
END $$;
GRANT app_tenant TO CURRENT_USER WITH SET TRUE, INHERIT FALSE;
GRANT USAGE ON SCHEMA public TO app_tenant;

-- 2. Workspace settings that used to live in configs/*.yaml.
ALTER TABLE workspaces ADD COLUMN IF NOT EXISTS market   text NOT NULL DEFAULT 'IN';
ALTER TABLE workspaces ADD COLUMN IF NOT EXISTS language text NOT NULL DEFAULT 'en';

-- 3. The pilot workspace that owns all existing data.
DO $$
DECLARE org uuid;
BEGIN
    IF NOT EXISTS (SELECT 1 FROM workspaces) THEN
        INSERT INTO organizations (name) VALUES ('Sephora India') RETURNING org_id INTO org;
        INSERT INTO workspaces (org_id, name, slug, config_path, market, language)
        VALUES (org, 'Sephora India pilot', 'sephora-india-pilot', 'configs/beauty_india.yaml',
                'IN', 'en');
    END IF;
END $$;

-- 4. workspace_id on every data table, backfilled to the pilot, then required.
CREATE OR REPLACE FUNCTION current_workspace_id() RETURNS uuid
    LANGUAGE sql STABLE
    AS $$ SELECT NULLIF(current_setting('app.workspace_id', true), '')::uuid $$;
GRANT EXECUTE ON FUNCTION current_workspace_id() TO app_tenant;

DO $$
DECLARE
    t text;
    pilot uuid := (SELECT workspace_id FROM workspaces ORDER BY created_at LIMIT 1);
    tenant_tables text[] := ARRAY[
        'brands', 'prompts', 'domains', 'products', 'reference_facts',
        'bronze_runs', 'bronze_responses',
        'silver_citations', 'silver_brand_mentions', 'silver_response_chunks',
        'silver_product_mentions', 'silver_accuracy_checks',
        'gold_visibility', 'gold_source_share', 'gold_repeatability', 'gold_accuracy',
        'opportunities', 'recommendations', 'content_variants',
        'experiments', 'experiment_results',
        'validation_samples', 'validation_labels',
        'agent_runs'];
BEGIN
    FOREACH t IN ARRAY tenant_tables LOOP
        EXECUTE format('ALTER TABLE %I ADD COLUMN IF NOT EXISTS workspace_id uuid
                        REFERENCES workspaces (workspace_id) ON DELETE CASCADE', t);
        EXECUTE format('UPDATE %I SET workspace_id = %L WHERE workspace_id IS NULL', t, pilot);
        EXECUTE format('ALTER TABLE %I ALTER COLUMN workspace_id SET DEFAULT current_workspace_id()', t);
        EXECUTE format('ALTER TABLE %I ALTER COLUMN workspace_id SET NOT NULL', t);
        EXECUTE format('CREATE INDEX IF NOT EXISTS %I ON %I (workspace_id)', t || '_ws_idx', t);
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('DROP POLICY IF EXISTS tenant_isolation ON %I', t);
        EXECUTE format('CREATE POLICY tenant_isolation ON %I TO app_tenant
                        USING (workspace_id = current_workspace_id())
                        WITH CHECK (workspace_id = current_workspace_id())', t);
        EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON %I TO app_tenant', t);
    END LOOP;
END $$;

-- 5. Keys that were global become per workspace.
ALTER TABLE bronze_responses DROP CONSTRAINT IF EXISTS bronze_responses_prompt_id_fkey;
ALTER TABLE opportunities    DROP CONSTRAINT IF EXISTS opportunities_prompt_id_fkey;
ALTER TABLE silver_product_mentions DROP CONSTRAINT IF EXISTS silver_product_mentions_product_id_fkey;
ALTER TABLE silver_accuracy_checks  DROP CONSTRAINT IF EXISTS silver_accuracy_checks_fact_id_fkey;

ALTER TABLE brands DROP CONSTRAINT IF EXISTS brands_name_key;
ALTER TABLE brands ADD CONSTRAINT brands_ws_name_key UNIQUE (workspace_id, name);

ALTER TABLE prompts DROP CONSTRAINT IF EXISTS prompts_pkey;
ALTER TABLE prompts ADD CONSTRAINT prompts_pkey PRIMARY KEY (workspace_id, prompt_id);
ALTER TABLE prompts DROP CONSTRAINT IF EXISTS prompts_panel_version_text_key;
ALTER TABLE prompts ADD CONSTRAINT prompts_ws_panel_text_key UNIQUE (workspace_id, panel_version, text);

ALTER TABLE domains DROP CONSTRAINT IF EXISTS domains_pkey;
ALTER TABLE domains ADD CONSTRAINT domains_pkey PRIMARY KEY (workspace_id, domain);

ALTER TABLE products DROP CONSTRAINT IF EXISTS products_pkey;
ALTER TABLE products ADD CONSTRAINT products_pkey PRIMARY KEY (workspace_id, product_id);

ALTER TABLE reference_facts DROP CONSTRAINT IF EXISTS reference_facts_pkey;
ALTER TABLE reference_facts ADD CONSTRAINT reference_facts_pkey PRIMARY KEY (workspace_id, fact_id);
ALTER TABLE reference_facts
    DROP CONSTRAINT IF EXISTS reference_facts_subject_type_subject_attribute_ref_version_key;
ALTER TABLE reference_facts ADD CONSTRAINT reference_facts_ws_subject_key
    UNIQUE (workspace_id, subject_type, subject, attribute, ref_version);

-- Child rows must point at a parent in the same workspace.
ALTER TABLE bronze_responses ADD CONSTRAINT bronze_responses_prompt_fkey
    FOREIGN KEY (workspace_id, prompt_id) REFERENCES prompts (workspace_id, prompt_id);
ALTER TABLE opportunities ADD CONSTRAINT opportunities_prompt_fkey
    FOREIGN KEY (workspace_id, prompt_id) REFERENCES prompts (workspace_id, prompt_id);
ALTER TABLE silver_product_mentions ADD CONSTRAINT silver_product_mentions_product_fkey
    FOREIGN KEY (workspace_id, product_id) REFERENCES products (workspace_id, product_id);
ALTER TABLE silver_accuracy_checks ADD CONSTRAINT silver_accuracy_checks_fact_fkey
    FOREIGN KEY (workspace_id, fact_id) REFERENCES reference_facts (workspace_id, fact_id);

-- 6. Shared platform content: the knowledge base, readable and refreshable by any workspace.
DO $$
DECLARE t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['kb_documents', 'kb_chunks'] LOOP
        EXECUTE format('DROP POLICY IF EXISTS shared_content ON %I', t);
        EXECUTE format('CREATE POLICY shared_content ON %I TO app_tenant USING (true) WITH CHECK (true)', t);
        EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON %I TO app_tenant', t);
    END LOOP;
END $$;

-- 7. Accounts: a workspace-scoped session may read its own workspace and write its audit trail.
DROP POLICY IF EXISTS own_workspace ON workspaces;
CREATE POLICY own_workspace ON workspaces FOR SELECT TO app_tenant
    USING (workspace_id = current_workspace_id());
GRANT SELECT ON workspaces TO app_tenant;

DROP POLICY IF EXISTS own_audit ON audit_log;
CREATE POLICY own_audit ON audit_log TO app_tenant
    USING (workspace_id = current_workspace_id())
    WITH CHECK (workspace_id = current_workspace_id());
GRANT SELECT, INSERT ON audit_log TO app_tenant;

GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO app_tenant;

COMMENT ON COLUMN workspaces.config_path IS
    'Seed file the brand set was first loaded from (brands now live in the brands table)';

INSERT INTO schema_migrations (filename) VALUES ('009_workspace_tenancy.sql') ON CONFLICT DO NOTHING;
