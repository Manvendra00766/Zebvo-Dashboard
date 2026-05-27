-- Supabase PostgreSQL Migration: Initial Schema
-- Created: 2026-05-27
-- Description: Sets up the base schema, constraints, indexes, and Row Level Security (RLS) policies for the social media scraper dashboard.

-- Enable UUID extension if not already present
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- =========================================================================
-- 1. Create Tables
-- =========================================================================

-- Table: clusters
CREATE TABLE IF NOT EXISTS clusters (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    label TEXT NOT NULL,
    post_count INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Table: posts
CREATE TABLE IF NOT EXISTS posts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    platform TEXT NOT NULL,
    post_id TEXT NOT NULL UNIQUE,
    handle TEXT NOT NULL,
    content TEXT,
    content_translated JSONB NOT NULL DEFAULT '{}'::jsonb,
    language TEXT,
    category TEXT,
    sentiment TEXT,
    summary TEXT,
    cluster_id UUID REFERENCES clusters(id) ON DELETE SET NULL,
    region TEXT,
    engagement_score INTEGER NOT NULL DEFAULT 0,
    likes INTEGER NOT NULL DEFAULT 0,
    comments INTEGER NOT NULL DEFAULT 0,
    shares INTEGER NOT NULL DEFAULT 0,
    is_gibberish BOOLEAN NOT NULL DEFAULT FALSE,
    url TEXT,
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    published_at TIMESTAMPTZ,

    -- Enforce platforms supported by the scraper
    CONSTRAINT chk_posts_platform CHECK (
        platform IN ('twitter', 'reddit', 'youtube', 'instagram', 'linkedin', 'tiktok')
    ),

    -- Enforce valid categories for passport & social scraper analysis
    CONSTRAINT chk_posts_category CHECK (
        category IN (
            'Application', 'Renewal', 'Appointments', 'Tatkal', 'Visa', 
            'Travel Issues', 'Government Announcements', 'Scams/Fraud', 
            'News', 'Personal Experiences'
        )
    ),

    -- Enforce standard sentiment categories
    CONSTRAINT chk_posts_sentiment CHECK (
        sentiment IN ('positive', 'negative', 'neutral')
    )
);

-- Table: scrape_logs
CREATE TABLE IF NOT EXISTS scrape_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    platform TEXT NOT NULL,
    status TEXT NOT NULL,
    posts_fetched INTEGER NOT NULL DEFAULT 0,
    error_message TEXT,
    ran_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    -- Enforce platform constraint matching posts
    CONSTRAINT chk_scrape_logs_platform CHECK (
        platform IN ('twitter', 'reddit', 'youtube', 'instagram', 'linkedin', 'tiktok')
    ),

    -- Enforce scrape log result statuses
    CONSTRAINT chk_scrape_logs_status CHECK (
        status IN ('success', 'failed')
    )
);

-- =========================================================================
-- 2. Create Performance Indexes
-- =========================================================================

-- Platform index (highly filtered for dashboard tabs)
CREATE INDEX IF NOT EXISTS idx_posts_platform ON posts(platform);

-- Category index (used for sorting and category breakdown charts)
CREATE INDEX IF NOT EXISTS idx_posts_category ON posts(category);

-- Sentiment index (used for sentiment charts)
CREATE INDEX IF NOT EXISTS idx_posts_sentiment ON posts(sentiment);

-- Published At index (crucial for time-series charts and date range filtering)
CREATE INDEX IF NOT EXISTS idx_posts_published_at ON posts(published_at DESC);

-- Cluster ID index (optimizes joins for topic analysis)
CREATE INDEX IF NOT EXISTS idx_posts_cluster_id ON posts(cluster_id) WHERE cluster_id IS NOT NULL;

-- Is Gibberish index (optimizes cleaning filter for dashboard data)
CREATE INDEX IF NOT EXISTS idx_posts_is_gibberish ON posts(is_gibberish) WHERE is_gibberish = TRUE;

-- Scrape log sorting index (renders execution history in descending order)
CREATE INDEX IF NOT EXISTS idx_scrape_logs_ran_at ON scrape_logs(ran_at DESC);

-- =========================================================================
-- 3. Row Level Security (RLS) Configuration
-- =========================================================================

-- Enable RLS across all tables
ALTER TABLE clusters ENABLE ROW LEVEL SECURITY;
ALTER TABLE posts ENABLE ROW LEVEL SECURITY;
ALTER TABLE scrape_logs ENABLE ROW LEVEL SECURITY;

-- -------------------------
-- CLUSTERS POLICIES
-- -------------------------

-- Policy: Allow read access to all authenticated and anonymous clients
CREATE POLICY "Allow public read access to clusters" 
ON clusters FOR SELECT 
TO public 
USING (true);

-- Policy: Allow write operations only to authorized backend roles
CREATE POLICY "Allow authorized backend write access to clusters" 
ON clusters FOR ALL 
TO authenticated, service_role 
USING (true) 
WITH CHECK (true);

-- -------------------------
-- POSTS POLICIES
-- -------------------------

-- Policy: Allow read access to all authenticated and anonymous clients
CREATE POLICY "Allow public read access to posts" 
ON posts FOR SELECT 
TO public 
USING (true);

-- Policy: Allow write operations only to authorized backend roles (e.g. Scraper Agents)
CREATE POLICY "Allow authorized backend write access to posts" 
ON posts FOR ALL 
TO authenticated, service_role 
USING (true) 
WITH CHECK (true);

-- -------------------------
-- SCRAPE LOGS POLICIES
-- -------------------------

-- Policy: Allow read access to all authenticated and anonymous clients
CREATE POLICY "Allow public read access to scrape_logs" 
ON scrape_logs FOR SELECT 
TO public 
USING (true);

-- Policy: Allow write operations only to authorized backend roles (e.g. System Cron Scrapers)
CREATE POLICY "Allow authorized backend write access to scrape_logs" 
ON scrape_logs FOR ALL 
TO authenticated, service_role 
USING (true) 
WITH CHECK (true);
