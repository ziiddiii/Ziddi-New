-- ============================================================
-- FIX: "permission denied for function ..." or
--      "permission denied for table ..." on a self-hosted copy
-- ============================================================
-- Run this WHOLE file ONCE in your new host's SQL editor (or psql)
-- after restoring the database. Safe to run more than once.
-- Every table keeps its row rules (RLS), so users still only see
-- and change what they are allowed to (e.g. only admins edit plans).
-- ============================================================

-- 1) Schema access
GRANT USAGE ON SCHEMA public TO anon, authenticated, service_role;

-- 2) Functions
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO authenticated, service_role;

-- 3) Tables (fixes "permission denied for table investment_plans" etc.)
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO authenticated;
GRANT ALL ON ALL TABLES IN SCHEMA public TO service_role;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO authenticated, service_role;

-- 4) Public pages visible before sign-in
GRANT SELECT ON public.community_posts, public.platform_content,
  public.promo_flashes, public.stock_settings, public.transfer_settings TO anon;

-- 5) Make sure row rules are on for every table
DO $$
DECLARE t record;
BEGIN
  FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' LOOP
    EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t.tablename);
  END LOOP;
END $$;

-- 6) Future tables/functions get the same access automatically
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT EXECUTE ON FUNCTIONS TO authenticated, service_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO authenticated;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO service_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO authenticated, service_role;

-- 7) Refresh the API's cache so changes apply immediately
NOTIFY pgrst, 'reload schema';
