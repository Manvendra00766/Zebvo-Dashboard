# Zebvo Passport Dashboard Monorepo

Welcome to the **Zebvo Passport Dashboard**! This production-grade monorepo contains a premium-quality full-stack analytics platform built to monitor, fetch, enrich, translate, and cluster social media posts related to passport services, visa applications, and travel bottlenecks. By combining modern frontends, robust REST APIs, local machine learning models, and secure cloud databases, the system provides real-time situational awareness and structured reporting in a visually stunning glassmorphic interface.

---

## 🏗️ Architecture Diagram

The system operates via a unidirectional flow starting from API endpoints, processed through heuristic and deep learning pipelines, persisted in a secure database layer, and served to a client-side interface:

```text
+--------------------------------------------------------------------------------+
|                                                                                |
|  SOCIAL PLATFORMS                                                              |
|  +--------------------+      +-----------------------+                         |
|  |     Reddit API     |      |    YouTube Data API   |                         |
|  +---------+----------+      +-----------+-----------+                         |
|            |                             |                                     |
|            v                             v                                     |
|  +---------------------------------------------------+                         |
|  |  SCRAPERS (praw, httpx async client with timeout)  |                         |
|  +-------------------------+-------------------------+                         |
|                            |                                                   |
|                            v                                                   |
|  +---------------------------------------------------+                         |
|  |  NLP ENRICHMENT PIPELINE (lazy-loaded AI models)   |                         |
|  |  - langdetect (ISO language code detection)       |                         |
|  |  - heuristics (bot/spam/gibberish detection)      |                         |
|  |  - Zero-Shot classification (BART categories)     |                         |
|  |  - RoBERTa (cardiffnlp sentiment analysis)         |                         |
|  |  - Gemini 1.5 Flash (AI summary <= 30 words)       |                         |
|  |  - SentenceTransformers + DBSCAN (clustering)     |                         |
|  +-------------------------+-------------------------+                         |
|                            |                                                   |
|                            v                                                   |
|  +---------------------------------------------------+                         |
|  |  SUPABASE POSTGRESQL DATABASE (PostgREST Rest API) |                         |
|  |  - base schema tables (posts, clusters, logs)     |                         |
|  |  - strict Row Level Security (RLS) policies       |                         |
|  +-------------------------+-------------------------+                         |
|                            ^                                                   |
|                            | (HTTP request queries)                            |
|                            v                                                   |
|  +---------------------------------------------------+                         |
|  |  FASTAPI BACKEND REST API                         |                         |
|  |  - SlowAPI rate limiter (100 req/min)             |                         |
|  |  - X-API-Key dependency validation                |                         |
|  |  - 1MB body size limit receive channel middleware  |                         |
|  |  - security headers (XSS, Sniffing, Frame)        |                         |
|  +-------------------------+-------------------------+                         |
|                            ^                                                   |
|                            | (fetch JSON data / streams)                       |
|                            v                                                   |
|  +---------------------------------------------------+                         |
|  |  NEXT.JS 14 DASHBOARD FRONTEND                    |                         |
|  |  - TanStack Query caching state managers          |                         |
|  |  - dynamic filters & infinite scroll grids        |                         |
|  |  - dynamic post translations (GoogleTranslator)   |                         |
|  +---------------------------------------------------+                         |
|                                                                                |
+--------------------------------------------------------------------------------+
```

---

## 🛠️ Tech Stack

| Layer | Key Technologies | Details / Purpose |
| :--- | :--- | :--- |
| **Frontend** | Next.js 14 (App Router), React 18, TypeScript, Tailwind CSS, shadcn/ui | Premium glassmorphic analytics dashboard with real-time polling hooks and TanStack Query state caching. |
| **Backend** | FastAPI (Python 3.11+), Uvicorn, APScheduler, ReportLab | Async ASGI service handling queries, manual scraping triggers, metrics aggregates, and PDF report creation. |
| **Database** | Supabase (PostgreSQL 15), PostgREST, RLS policies | Hardened database layer utilizing schema constraints and strict permission scopes. |
| **NLP Pipeline** | HuggingFace (transformers), langdetect, sentence-transformers, scikit-learn | Local language detection, spam checkers, zero-shot categorizations, RoBERTa sentiments, and DBSCAN topic clustering. |
| **Translation** | deep-translator (GoogleTranslator) | Free concurrent translation to 10 languages (integrated with database-level PostgREST caching). |
| **AI Integration** | Google Generative AI (`gemini-1.5-flash`) | Contextual summaries (under 30 words) for long posts and travel issues. |
| **Deployment** | Vercel (Frontend), Render (Backend), Supabase Cloud (DB) | Serverless frontend deployment coupled with long-running backend engines. |

---

## 🔄 Step-by-Step Data Flow

1. **Triggering**: A scrape cycle is triggered either automatically every 30 minutes via the backend `APScheduler` cron task or manually by clicking the dashboard's **"Scrape Now"** button (which executes a secure background `POST /api/scrape` call).
2. **Ingestion**: Scrapers query the **Reddit PRAW client** (searching 6 target subreddits for `"passport"`) and the **YouTube Data API v3** (searching for `"passport India"`). Data is retrieved with strict 10-second timeouts and verified SSL certificates.
3. **Filtering & Categorization**: The ingested posts are pushed through the NLP Pipeline:
   * **Language Check**: Language is detected using `langdetect` (falling back to `"en"`).
   * **Gibberish Filtering**: Heuristic filters mark short text, character repetitions, or high special-character ratios as spam.
   * **Topic Classification**: Valid posts are classified using Hugging Face Zero-Shot Classification (`facebook/bart-large-mnli`) and mapped to strict database constraints (`Application`, `Renewal`, `Visa`, etc.).
4. **Sentiment & Summarization**:
   * Sentiments are graded as `positive`, `negative`, or `neutral` via Cardiff RoBERTa model (`cardiffnlp/twitter-roberta-base-sentiment-latest`).
   * Summaries of 30 words or less are generated using `gemini-1.5-flash` (falling back to simple character slicing if the Gemini key is absent).
5. **Clustering**: Post content is converted to semantic vectors using `sentence-transformers/all-MiniLM-L6-v2`. A **DBSCAN Clustering algorithm** scans these vectors to group related posts into topics. The discovered clusters are registered in Supabase, and the post rows are updated with their respective `cluster_id` foreign keys.
6. **Persistence**: The enriched posts and scraping logs are bulk upserted into the Supabase database using PostgREST `resolution=merge-duplicates` headers to prevent duplicates on `post_id`.
7. **Serving**: The Next.js Dashboard queries the FastAPI backend to display real-time counters, horizontal sentiment ratio charts, topic accordion blocks, and detailed post grids with infinite scroll.
8. **On-Demand Translations**: Clicking a language code on a post card queries `/api/posts/{id}/translate`, which translates the content to the selected language using concurrent threadpools, patches the Supabase row, and displays the cached result instantly on future visits.

---

## 🚀 Setup Instructions

### 📋 Prerequisites
Ensure you have the following installed on your developer environment:
* **Node.js** (v18.0.0 or later)
* **npm** (v9.0.0 or later)
* **Python** (v3.11.x)
* **Git** (with Git Bash for Windows shell scripts)

---

### 📥 1. Clone the Repository
Clone the repository to your local machine:
```bash
git clone https://github.com/your-org/zebvo-passport-dashboard.git
cd zebvo-passport-dashboard
```

---

### 🔑 2. Environment Variables Configuration
Copy `.env.example` to create your active `.env` file at the root:
```bash
cp .env.example .env
```
Open `.env` and fill in the required keys:
* **SUPABASE_URL** & **SUPABASE_SERVICE_ROLE_KEY**: Obtain from your Supabase Project Settings (API tab).
* **INTERNAL_API_KEY**: A secure arbitrary string used to protect administrative endpoints (e.g. `zebvo-secure-12345`).
* **REDDIT_CLIENT_ID** & **REDDIT_CLIENT_SECRET**: Your Reddit API credentials.
* **YOUTUBE_API_KEY**: Google Cloud YouTube v3 key.
* **GEMINI_API_KEY**: Gemini Developer API key.

---

### 🗄️ 3. Supabase Schema Migration
1. Go to your [Supabase Dashboard](https://supabase.com).
2. Open the **SQL Editor** tab in your project.
3. Paste the contents of the initial schema [20260527123000_init_schema.sql](file:///D:/projects/Social%20Media%20Scraper%20Dashboard/supabase/migrations/20260527123000_init_schema.sql) and run it to create tables, indexes, constraints, and RLS policies.
4. Paste the contents of the security hardening script [20260527124200_security_hardening.sql](file:///D:/projects/Social%20Media%20Scraper%20Dashboard/supabase/migrations/20260527124200_security_hardening.sql) and run it to drop permissive access and lock down Row Level Security.

---

### 🔑 4. Third-Party API Setup

#### A. Reddit API App Credentials
1. Navigate to [Reddit App Preferences](https://www.reddit.com/prefs/apps).
2. Click **"are you a developer? create another app..."** at the bottom.
3. Provide details:
   * **Name**: `ZebvoPassportDashboard`
   * **App Type**: Select **script**.
   * **Description**: `Social scraper dashboard for passport monitoring.`
   * **About URL** & **Redirect URI**: Set to `http://localhost:8000` (unused for script type).
4. Save the app. Copy your **Client ID** (under the app name) and **Client Secret** (labeled "secret") into your `.env` file.
*(Placeholder: [See Screenshot Guide here](https://imgur.com/example-reddit-api-setup))*

#### B. YouTube API Key
1. Open the [Google Cloud Console](https://console.cloud.google.com).
2. Create a new project or select an existing one.
3. Navigate to **Library**, search for **YouTube Data API v3**, and click **Enable**.
4. Navigate to **Credentials** -> **Create Credentials** -> **API Key**.
5. Copy this key into `YOUTUBE_API_KEY` in your `.env`.

#### C. Gemini AI Key
1. Visit [Google AI Studio](https://aistudio.google.com).
2. Click **Get API key** on the top-left sidebar.
3. Create a key in a new or existing Google Cloud project.
4. Copy the secret key into `GEMINI_API_KEY` in your `.env`.

---

### 🏃‍♂️ 5. Execution Guides

#### Method A: Run Locally (Recommended)
We provide a unified startup shell script that handles package compiling and concurrent server execution:
```bash
# Set execution permission if on Unix-like environments
chmod +x start.sh

# Run the unified bootstrapper
./start.sh
```
This script automatically:
1. Creates the Python virtual environment (`venv`) inside `/backend` if it is missing.
2. Upgrades `pip` and installs all packages defined in `requirements.txt`.
3. Boots up the **FastAPI REST API** (`uvicorn app.main:app --port 8000`) in the background.
4. Installs the frontend node modules and starts the **Next.js Frontend dev server** on `http://localhost:3000`.
5. Gracefully kills the background FastAPI task when you hit `Ctrl+C` in Git Bash or Terminal.

#### Method B: Running with Docker Compose
*Note: Ensure your local docker engine is active before executing.*
```bash
docker-compose up --build
```
The services will be exposed at:
* Frontend Dashboard: `http://localhost:3000`
* Backend REST API: `http://localhost:8000`

---

## 🔌 API Endpoints Reference

All administrative, state-changing, or bulk export endpoints strictly require authentication. You must pass a secret header matching your `.env`'s `INTERNAL_API_KEY` value:
* **Header**: `X-API-Key: your-key-here`
* **Query Parameter Fallback** (Optional): `?api_key=your-key-here`

| Method | Path | Auth Required | Description | Example JSON Response |
| :--- | :--- | :--- | :--- | :--- |
| **GET** | `/health` | No | Uptime health status check | `{"status": "healthy", "version": "1.0.0", "uptimeSeconds": 3600}` |
| **GET** | `/api/posts` | No | Paginated & filtered posts | `{"posts": [...], "pagination": {"total_items": 120, "page": 1, "limit": 20}}` |
| **GET** | `/api/clusters` | No | Semantically grouped topics | `[{"id": "uuid", "label": "Status, Delay, Processing", "post_count": 12}]` |
| **GET** | `/api/posts/{id}/translate` | No | Concurrent translation | `{"en": "Passport delay issues", "hi": "पासपोर्ट में देरी की समस्या", ...}` |
| **GET** | `/api/stats` | No | Aggegated dashboard counters | `{"total_posts": 280, "platform_breakdown": {"reddit": 120, "youtube": 160}}` |
| **POST** | `/api/scrape` | Yes | Triggers scrape background run | `{"job_id": "uuid", "status": "pending", "message": "Scrape queued."}` |
| **GET** | `/api/scrape/status/{job_id}`| No | Fetch manual scrape progress | `{"status": "completed", "posts_scraped": 24, "error": null}` |
| **GET** | `/api/export` | Yes | Streams filtered CSV or PDF file | *Stream Attachment File (csv or pdf)* |

---

## 🛡️ Free API Limits & Adherence

This application is strictly designed to operate within the quotas of **free/developer API tiers** to avoid unexpected operational charges:

1. **Reddit PRAW API**: Uses an authentic personal script User-Agent to retrieve posts without rate exceptions. Operates strictly under PRAW's read-only limit boundaries. Synchronous calls are routed through async threadpools to prevent backend event loop blocks.
2. **YouTube Data API v3**: Operates under Google's daily **10,000 free quota units** limit. Our scaper optimizes queries by grouping details and statistics for multiple video IDs into a **single comma-separated HTTP request**, keeping cost under 3 quota points per manual or automated run.
3. **Gemini AI Developer Key**: Operates within the **15 RPM (Requests Per Minute)** and **1M TPM (Tokens Per Minute)** free tier limit of `gemini-1.5-flash`. The backend pipeline restricts post summaries to 30 words or less and bypasses Gemini summaries for posts flagged as spam.
4. **deep-translator Library**: Utilizes free web translation endpoints to execute 10 concurrent languages translations asynchronously on threadpools.
5. **SlowAPI Rate Limiter**: The backend API enforces a strict limit of **100 requests per minute** per client IP, mitigating malicious denial-of-service (DoS) attempts or frontend fetch loops.
6. **Translation Caching**: The `/api/posts/{id}/translate` endpoint automatically caches translation JSON objects in the Supabase database. If a translation is requested, the system performs a quick lookup first, ensuring the translation API is **never queried twice** for the same content.

---

## ⚠️ Known Limitations & Workarounds

* **Twitter/X & Instagram API Restrictions**: Twitter/X and Instagram do not provide free API endpoints for search and ingestion. Our scrapers bypass this limitation by targeting high-engagement open sources (Reddit subreddits and YouTube channels) where travelers actively share passport, Tatkal, and visa personal experiences.
* **Workaround for Multi-Platform Coverage**: The database schema, whitelists, and Next.js frontend support `twitter`, `instagram`, `linkedin`, and `tiktok` platforms. Admins can expand coverage by:
  1. Setting up offline scraper scripts that output standard CSV formats.
  2. Importing them securely using the authenticated `/api/export` endpoint matching custom column headers.
  3. Deploying third-party open-source scrapers (like `apify` or `twikit`) to dump feeds directly into Supabase tables, where RLS policies allow authenticated `service_role` edits.

---

## 🌐 Production Deployment Guide

### 1. Database Setup: Supabase Cloud
1. Create a free account at [Supabase](https://supabase.com).
2. Initialize a new project and select your preferred region.
3. Run the initial schema migration [20260527123000_init_schema.sql](file:///D:/projects/Social%20Media%20Scraper%20Dashboard/supabase/migrations/20260527123000_init_schema.sql) and the security hardening script [20260527124200_security_hardening.sql](file:///D:/projects/Social%20Media%20Scraper%20Dashboard/supabase/migrations/20260527124200_security_hardening.sql) in the **SQL Editor**.
4. Retrieve the **Project URL** and **service_role API Key** from Settings -> API.

### 2. Backend Hosting: Render.com
1. Create an account at [Render](https://render.com).
2. Click **New** -> **Web Service** and connect this repository.
3. Configure settings:
   * **Root Directory**: `backend`
   * **Environment**: `Python 3`
   * **Build Command**: `pip install -r requirements.txt`
   * **Start Command**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
4. Go to **Advanced** -> **Environment Variables** and add all variables specified in `.env.example`.
5. Set `INTERNAL_API_KEY` to a highly secure randomly generated string.

### 3. Frontend Hosting: Vercel
1. Create an account at [Vercel](https://vercel.com).
2. Connect your Git repository.
3. Select the **frontend** directory as the root folder.
4. Configure variables:
   * **NEXT_PUBLIC_SUPABASE_URL**: Your Supabase project URL.
   * **NEXT_PUBLIC_SUPABASE_ANON_KEY**: Your Supabase anonymous public API key.
   * **NEXT_PUBLIC_DEMO_MODE**: `false` (forces direct database queries).
5. Click **Deploy**. Vercel will automatically build the Next.js App Router static pages and deploy the application worldwide!
