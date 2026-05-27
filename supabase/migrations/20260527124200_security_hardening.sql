-- Supabase PostgreSQL Hardening Migration: RLS Security Policy SQL
-- Created: 2026-05-27
-- Description: Hardens database security by dropping permissive policies, enabling strict RLS,
--              granting read-only SELECT permissions to public anon/authenticated keys, 
--              and full CRUD access exclusively to the service_role key.

-- =========================================================================
-- 1. Enable Row Level Security (RLS)
-- =========================================================================
ALTER TABLE clusters ENABLE ROW LEVEL SECURITY;
ALTER TABLE posts ENABLE ROW LEVEL SECURITY;
ALTER TABLE scrape_logs ENABLE ROW LEVEL SECURITY;

-- =========================================================================
-- 2. Drop Existing Policies (Avoid Conflicts)
-- =========================================================================
DROP POLICY IF EXISTS "Allow public read access to clusters" ON clusters;
DROP POLICY IF EXISTS "Allow authorized backend write access to clusters" ON clusters;
DROP POLICY IF EXISTS "Allow public read access to posts" ON posts;
DROP POLICY IF EXISTS "Allow authorized backend write access to posts" ON posts;
DROP POLICY IF EXISTS "Allow public read access to scrape_logs" ON scrape_logs;
DROP POLICY IF EXISTS "Allow authorized backend write access to scrape_logs" ON scrape_logs;

DROP POLICY IF EXISTS "Allow public read access to clusters v2" ON clusters;
DROP POLICY IF EXISTS "Allow service_role full access to clusters" ON clusters;
DROP POLICY IF EXISTS "Allow public read access to posts v2" ON posts;
DROP POLICY IF EXISTS "Allow service_role full access to posts" ON posts;
DROP POLICY IF EXISTS "Allow public read access to scrape_logs v2" ON scrape_logs;
DROP POLICY IF EXISTS "Allow service_role full access to scrape_logs" ON scrape_logs;

-- =========================================================================
-- 3. Define Hardened Policies: Clusters Table
-- =========================================================================

-- Policy A: Grant SELECT permission strictly to anon (and authenticated) public keys
CREATE POLICY "Allow public read access to clusters v2" 
ON clusters FOR SELECT 
TO anon, authenticated 
USING (true);

-- Policy B: Grant full administrative (CRUD) privileges exclusively to the service_role
CREATE POLICY "Allow service_role full access to clusters" 
ON clusters FOR ALL 
TO service_role 
USING (true) 
WITH CHECK (true);

-- =========================================================================
-- 4. Define Hardened Policies: Posts Table
-- =========================================================================

-- Policy A: Grant SELECT permission strictly to anon (and authenticated) public keys
CREATE POLICY "Allow public read access to posts v2" 
ON posts FOR SELECT 
TO anon, authenticated 
USING (true);

-- Policy B: Grant full administrative (CRUD) privileges exclusively to the service_role
CREATE POLICY "Allow service_role full access to posts" 
ON posts FOR ALL 
TO service_role 
USING (true) 
WITH CHECK (true);

-- =========================================================================
-- 5. Define Hardened Policies: Scrape Logs Table
-- =========================================================================

-- Policy A: Grant SELECT permission strictly to anon (and authenticated) public keys
CREATE POLICY "Allow public read access to scrape_logs v2" 
ON scrape_logs FOR SELECT 
TO anon, authenticated 
USING (true);

-- Policy B: Grant full administrative (CRUD) privileges exclusively to the service_role
CREATE POLICY "Allow service_role full access to scrape_logs" 
ON scrape_logs FOR ALL 
TO service_role 
USING (true) 
WITH CHECK (true);
