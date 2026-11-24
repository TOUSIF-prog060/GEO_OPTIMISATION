-- 008: accounts, workspaces and access control (production plan, phase P1a).
--
-- 1. Lock the public Data API. Supabase exposes every table in `public` through its REST API
--    to anyone holding the publishable key, which is shipped to browsers. With row-level
--    security off, any table that grants SELECT to `anon` is world-readable. The app
--    connects as the table owner (`postgres`, which bypasses RLS), so enabling RLS without
--    policies denies the public API and leaves the app untouched. Tables created later
--    (for example by LangGraph's checkpointer) lose the default grants as well.
DO $$
DECLARE t record;
BEGIN
    FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' LOOP
        EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t.tablename);
    END LOOP;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
        REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anon, authenticated;
        REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM anon, authenticated;
        ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM anon, authenticated;
        ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM anon, authenticated;
    END IF;
END $$;

-- 2. Tenancy. An organisation (customer account) owns workspaces; a workspace is one tracked
--    brand with its competitors. People get a role per workspace.
CREATE TABLE IF NOT EXISTS organizations (
    org_id     uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name       text NOT NULL CHECK (length(name) BETWEEN 1 AND 120),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS workspaces (
    workspace_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id       uuid NOT NULL REFERENCES organizations (org_id) ON DELETE CASCADE,
    name         text NOT NULL CHECK (length(name) BETWEEN 1 AND 120),
    slug         text NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9][a-z0-9-]{1,62}$'),
    config_path  text,          -- P1a: brand set still comes from this YAML; P1b moves it here
    created_at   timestamptz NOT NULL DEFAULT now()
);

-- user_id is Supabase Auth's auth.users.id. Email is copied for display and audit.
CREATE TABLE IF NOT EXISTS memberships (
    workspace_id uuid NOT NULL REFERENCES workspaces (workspace_id) ON DELETE CASCADE,
    user_id      uuid NOT NULL,
    email        text NOT NULL,
    role         text NOT NULL CHECK (role IN ('owner', 'editor', 'viewer')),
    created_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (workspace_id, user_id)
);
CREATE INDEX IF NOT EXISTS memberships_user_idx ON memberships (user_id);

-- Remove memberships when a Supabase user is deleted.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.tables
               WHERE table_schema = 'auth' AND table_name = 'users')
       AND NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'memberships_user_fk') THEN
        ALTER TABLE memberships ADD CONSTRAINT memberships_user_fk
            FOREIGN KEY (user_id) REFERENCES auth.users (id) ON DELETE CASCADE;
    END IF;
END $$;

-- Invite by email before the person has an account. Accepted on their first verified sign-in.
CREATE TABLE IF NOT EXISTS invitations (
    workspace_id uuid NOT NULL REFERENCES workspaces (workspace_id) ON DELETE CASCADE,
    email        text NOT NULL CHECK (email = lower(email) AND position('@' in email) > 1),
    role         text NOT NULL CHECK (role IN ('owner', 'editor', 'viewer')),
    invited_by   text NOT NULL,
    created_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (workspace_id, email)
);

-- Who did what. Append-only from the app.
CREATE TABLE IF NOT EXISTS audit_log (
    audit_id     bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    workspace_id uuid REFERENCES workspaces (workspace_id) ON DELETE CASCADE,
    user_id      uuid,
    email        text,
    action       text NOT NULL,
    target       text,
    detail       jsonb NOT NULL DEFAULT '{}'::jsonb,
    at           timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS audit_log_ws_at_idx ON audit_log (workspace_id, at DESC);

ALTER TABLE organizations ENABLE ROW LEVEL SECURITY;
ALTER TABLE workspaces    ENABLE ROW LEVEL SECURITY;
ALTER TABLE memberships   ENABLE ROW LEVEL SECURITY;
ALTER TABLE invitations   ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_log     ENABLE ROW LEVEL SECURITY;

-- Reviews now record a signed-in user's email instead of typed initials.
COMMENT ON COLUMN recommendations.reviewed_by  IS 'Email of the signed-in reviewer (initials before 008)';
COMMENT ON COLUMN content_variants.reviewed_by IS 'Email of the signed-in reviewer (initials before 008)';

INSERT INTO schema_migrations (filename) VALUES ('008_accounts.sql') ON CONFLICT DO NOTHING;
