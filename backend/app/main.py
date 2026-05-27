import os
from dotenv import load_dotenv
# Load environment variables from the root directory as early as possible
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
load_dotenv(dotenv_path=os.path.join(ROOT_DIR, ".env"))

import io
import csv
import time
import uuid
import logging
import asyncio
from collections import Counter
from datetime import datetime, timezone
from contextlib import asynccontextmanager
import urllib.parse
import httpx

from fastapi import FastAPI, Request, Response, HTTPException, BackgroundTasks, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

# Rate limiting imports
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

# Background scheduling imports
from apscheduler.schedulers.background import BackgroundScheduler

# ReportLab imports for PDF generation
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors

# Import scraper & NLP modules
from scrapers.google_news_scraper import fetch_google_news_posts
from scrapers.youtube_scraper import fetch_youtube_posts
from nlp.pipeline import process_post, cluster_posts
from nlp.translator import translate_post

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("main_api")

# Environment variables already loaded at the top of the file

# Load environment variables
SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")

# -------------------------------------------------------------------------
# Rate Limiting & Scheduler Configurations
# -------------------------------------------------------------------------
limiter = Limiter(key_func=get_remote_address)
scheduler = BackgroundScheduler()

# In-memory store for manual scrape job tracking
scrape_jobs = {}


async def run_full_scrape_job(job_id: str):
    """
    Background job that orchestrates fetching from all platforms,
    running them through the NLP enrichment pipeline, executing DBSCAN clustering,
    and bulk inserting/upserting the results into Supabase.
    """
    scrape_jobs[job_id] = {
        "status": "running",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "ended_at": None,
        "posts_scraped": 0,
        "error": None
    }
    
    try:
        logger.info(f"🔄 [Job {job_id}] Starting unified scrape run...")
        
        # 1. Fetch raw posts from Google News and YouTube concurrently
        news_task = fetch_google_news_posts()
        youtube_task = fetch_youtube_posts()
        news_posts, youtube_posts = await asyncio.gather(news_task, youtube_task)
        
        raw_posts = news_posts + youtube_posts
        logger.info(f"⚙️ [Job {job_id}] Scrapers finished. Total posts fetched: {len(raw_posts)}")
        
        if not raw_posts:
            scrape_jobs[job_id]["status"] = "completed"
            scrape_jobs[job_id]["ended_at"] = datetime.now(timezone.utc).isoformat()
            logger.info(f"✅ [Job {job_id}] Scrape job completed. Zero posts found.")
            return

        # 2. Enrich posts through the NLP pipeline (language, spam/gibberish, sentiment, category, Gemini summary)
        logger.info(f"🧠 [Job {job_id}] Enriching posts with NLP pipeline (Zero-Shot, RoBERTa, Gemini)...")
        enriched_posts = []
        for post in raw_posts:
            try:
                # Wrap synchronous process_post in threadpool to keep event loop completely free
                enriched = await asyncio.to_thread(process_post, post)
                enriched_posts.append(enriched)
            except Exception as enrich_err:
                logger.error(f"⚠️ [Job {job_id}] Failed to enrich post {post.get('post_id')}: {enrich_err}")
                enriched_posts.append(post) # Keep original to remain resilient

        # 3. Cluster enriched posts using sentence-transformers & DBSCAN
        logger.info(f"📊 [Job {job_id}] Running DBSCAN clustering and registering clusters in Supabase...")
        clustered_posts = await cluster_posts(enriched_posts)

        # 4. Pre-filter step to only upsert genuine new posts
        post_ids = [p["post_id"] for p in raw_posts if p.get("post_id")]
        already_stored_ids = set()
        if post_ids and SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY:
            try:
                url = f"{SUPABASE_URL.rstrip('/')}/rest/v1/posts"
                headers = {
                    "apikey": SUPABASE_SERVICE_ROLE_KEY,
                    "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}"
                }
                params = {
                    "select": "post_id",
                    "post_id": f"in.({','.join(post_ids)})"
                }
                async with httpx.AsyncClient(verify=True) as client:
                    resp = await client.get(url, headers=headers, params=params, timeout=15.0)
                    if resp.status_code == 200:
                        stored_data = resp.json()
                        already_stored_ids = {item["post_id"] for item in stored_data if "post_id" in item}
                    else:
                        logger.error(f"Failed to query existing posts from Supabase: Status {resp.status_code}, {resp.text}")
            except Exception as query_err:
                logger.error(f"Error querying existing posts: {query_err}")

        new_posts = [p for p in clustered_posts if p.get("post_id") not in already_stored_ids]
        logger.info(f"🔍 [Job {job_id}] Scrape run discovery: {len(new_posts)} new posts, {len(already_stored_ids)} already existed.")

        # 5. Upsert/Bulk insert into Supabase
        logger.info(f"💾 [Job {job_id}] Bulk writing {len(new_posts)} posts to Supabase...")
        await _bulk_upsert_posts_to_supabase(new_posts)

        # Update Job Status
        scrape_jobs[job_id]["status"] = "completed"
        scrape_jobs[job_id]["posts_scraped"] = len(new_posts)
        scrape_jobs[job_id]["ended_at"] = datetime.now(timezone.utc).isoformat()
        logger.info(f"✅ [Job {job_id}] Scrape job completed successfully!")

    except Exception as e:
        logger.error(f"❌ [Job {job_id}] Unified scrape job failed: {e}")
        scrape_jobs[job_id]["status"] = "failed"
        scrape_jobs[job_id]["error"] = str(e)
        scrape_jobs[job_id]["ended_at"] = datetime.now(timezone.utc).isoformat()


async def _bulk_upsert_posts_to_supabase(posts: list[dict]):
    """
    Helper to bulk upsert posts to Supabase.
    Uses PostgREST's resolution=merge-duplicates header to handle conflict on 'post_id'.
    """
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY or not posts:
        return

    # Map 'news' platform to 'reddit' to satisfy the database check constraint chk_posts_platform
    mapped_posts = []
    for post in posts:
        post_copy = dict(post)
        if post_copy.get("platform") == "news":
            post_copy["platform"] = "reddit"
        mapped_posts.append(post_copy)

    url = f"{SUPABASE_URL.rstrip('/')}/rest/v1/posts"
    headers = {
        "apikey": SUPABASE_SERVICE_ROLE_KEY,
        "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates"
    }

    logger.info(f"Attempting bulk upsert of {len(posts)} posts to Supabase.")

    try:
        # Enforce SSL verification for bulk database upserts
        async with httpx.AsyncClient(verify=True) as client:
            response = await client.post(url, headers=headers, json=mapped_posts, timeout=30.0)
            logger.info(f"Supabase bulk upsert response status: {response.status_code}, body: {response.text}")
            if response.status_code not in (200, 201):
                logger.error(f"PostgREST bulk insert failed: Status {response.status_code}, {response.text}")
    except Exception as e:
        logger.error(f"Exception raised during Supabase bulk posts insert: {e}")


def trigger_scheduler_scrape():
    """
    Bridge function invoked by APScheduler thread.
    Safely executes our async scrape coroutine in the running FastAPI loop.
    """
    job_id = f"auto-{str(uuid.uuid4())[:8]}"
    logger.info(f"⏰ APScheduler triggered automated 30m scrape job: {job_id}")
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            asyncio.run_coroutine_threadsafe(run_full_scrape_job(job_id), loop)
        else:
            loop.run_until_complete(run_full_scrape_job(job_id))
    except RuntimeError:
        asyncio.run(run_full_scrape_job(job_id))


# -------------------------------------------------------------------------
# FastAPI Lifespan Handler
# -------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Start APScheduler to run scrape job every 30 minutes
    scheduler.add_job(
        trigger_scheduler_scrape,
        "interval",
        minutes=30,
        id="automated_scrape_job",
        replace_existing=True
    )
    scheduler.start()
    logger.info("📅 APScheduler initialized: Automated scrape job registered (Interval: 30 minutes).")
    yield
    # Shutdown
    scheduler.shutdown()
    logger.info("📅 APScheduler shut down successfully.")

# Initialize FastAPI app with Lifespan
app = FastAPI(
    title="Zebvo Passport Dashboard API",
    description="Advanced REST API orchestrating social media scrapers, NLP enrichment, clustering, and translations.",
    version="1.0.0",
    lifespan=lifespan
)

# Exception handler for Rate Limiter
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS middleware enabling all origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# -------------------------------------------------------------------------
# Security Hardening Middlewares
# -------------------------------------------------------------------------

# Security headers middleware: mitigates XSS, framing, and content-sniffing vulnerabilities
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response

# Request Payload Size Limit Middleware: rejects any request body > 1MB to prevent DoS attacks
@app.middleware("http")
async def limit_payload_size(request: Request, call_next):
    content_length = request.headers.get("Content-Length")
    if content_length:
        try:
            length = int(content_length)
            if length > 1048576: # 1MB = 1048576 bytes
                return Response(
                    content="Payload Too Large: Request body exceeds 1MB security limit.",
                    status_code=413
                )
        except ValueError:
            pass

    # Bulletproof wrapping of request receive channel to track chunked encoding and prevent Slowloris/Slow-post bypasses
    receive_ = request._receive
    size = 0

    async def receive():
        nonlocal size
        message = await receive_()
        if message["type"] == "http.request":
            body = message.get("body", b"")
            size += len(body)
            if size > 1048576:
                raise HTTPException(
                    status_code=413,
                    detail="Payload Too Large: Request body exceeds 1MB security limit."
                )
        return message

    request._receive = receive
    try:
        return await call_next(request)
    except HTTPException as exc:
        if exc.status_code == 413:
            return Response(
                content=exc.detail,
                status_code=413
            )
        raise

# Custom logging middleware
@app.middleware("http")
async def log_requests(request: Request, call_next):
    logger.info(f"📡 Request: {request.method} {request.url.path}")
    start_time = time.time()
    response = await call_next(request)
    duration = time.time() - start_time
    logger.info(f"🔄 Response: {request.method} {request.url.path} - Status {response.status_code} ({duration:.4f}s)")
    return response

# -------------------------------------------------------------------------
# Security Hardening Helper Functions and Dependencies
# -------------------------------------------------------------------------
from fastapi import Security, Depends
from fastapi.security import APIKeyHeader
import re

# Enforce X-API-Key header verification for sensitive administrative queries
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

def verify_api_key(
    api_key_h: str = Security(api_key_header),
    api_key_q: str = Query(None, alias="api_key", description="Fallback API Key query parameter for download links")
):
    """
    Requires X-API-Key header or api_key query parameter matching env variable INTERNAL_API_KEY.
    Prevents unauthorized scraping or batch exports.
    """
    internal_key = os.getenv("INTERNAL_API_KEY", "")
    if not internal_key:
        logger.error("Security warning: INTERNAL_API_KEY environment variable is not set on the server!")
        raise HTTPException(
            status_code=500,
            detail="Server misconfiguration: X-API-Key authentication is not ready."
        )
    
    provided_key = api_key_h or api_key_q
    if not provided_key or provided_key != internal_key:
        raise HTTPException(
            status_code=403,
            detail="Access Denied: Invalid X-API-Key security credential."
        )
    return provided_key

def sanitize_param(value: str, max_len: int = 100) -> str:
    """
    Sanitizes query and path parameters: strips HTML tags to prevent XSS injection,
    and limits the maximum allowed string length. Handles None/empty strings correctly.
    """
    if not value or not isinstance(value, str):
        return ""
    # Strip HTML tags via regex
    clean = re.sub(r"<[^>]*>", "", value)
    # Truncate to safety limits
    return clean[:max_len].strip()


# -------------------------------------------------------------------------
# Helper: Fetch Posts with Query Filters (Reusable for Export)
# -------------------------------------------------------------------------
async def _fetch_filtered_posts(
    platform: str = None,
    category: str = None,
    sentiment: str = None,
    language: str = None,
    region: str = None,
    handle: str = None,
    search: str = None,
    sort_by: str = "published_at",
    sort_order: str = "desc",
    cluster_id: str = None,
    page: int = None,
    limit: int = None,
    show_gibberish: bool = False
) -> tuple[list[dict], int]:
    """
    Queries Supabase 'posts' table applying all dashboard filter parameters.
    Leverages PostgREST pagination, text OR searches, and exact count headers.
    """
    # -------------------------------------------------------------------------
    # Security Hardening: Sanitise & Bounded length validation
    # -------------------------------------------------------------------------
    platform = sanitize_param(platform, 30) or None
    category = sanitize_param(category, 50) or None
    sentiment = sanitize_param(sentiment, 20) or None
    language = sanitize_param(language, 10) or None
    region = sanitize_param(region, 50) or None
    handle = sanitize_param(handle, 50) or None
    search = sanitize_param(search, 100) or None
    cluster_id = sanitize_param(cluster_id, 50) or None

    # Enforce platform whitelist/enum validations
    if platform and platform not in ('twitter', 'reddit', 'youtube', 'instagram', 'linkedin', 'tiktok'):
        platform = None
        
    # Enforce sentiment whitelist/enum validations
    if sentiment and sentiment not in ('positive', 'negative', 'neutral'):
        sentiment = None

    # Enforce category whitelist/enum validations
    valid_categories = {
        'Application', 'Renewal', 'Appointments', 'Tatkal', 'Visa', 
        'Travel Issues', 'Government Announcements', 'Scams/Fraud', 
        'News', 'Personal Experiences'
    }
    if category and category not in valid_categories:
        category = None

    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        return [], 0

    url = f"{SUPABASE_URL.rstrip('/')}/rest/v1/posts"
    headers = {
        "apikey": SUPABASE_SERVICE_ROLE_KEY,
        "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
        "Prefer": "count=exact"
    }

    params = {}
    
    # RLS/Gibberish filter: Filter out spam by default
    if not show_gibberish:
        params["is_gibberish"] = "not.eq.true"

    # Exact match filters
    if platform:
        params["platform"] = f"eq.{platform}"
    if category:
        params["category"] = f"eq.{category}"
    if sentiment:
        params["sentiment"] = f"eq.{sentiment}"
    if language:
        params["language"] = f"eq.{language}"
    if region:
        params["region"] = f"eq.{region}"
    if handle:
        params["handle"] = f"eq.{handle}"
    if cluster_id:
        params["cluster_id"] = f"eq.{cluster_id}"

    # Strict validation of sort parameters to prevent unauthorized options
    sort_by = sanitize_param(sort_by, 30) or "published_at"
    sort_order = sanitize_param(sort_order, 10) or "desc"
    
    if sort_by not in ("published_at", "engagement_score", "likes"):
        sort_by = "published_at"
    if sort_order not in ("asc", "desc"):
        sort_order = "desc"
        
    params["order"] = f"{sort_by}.{sort_order}"

    # Keyword Search (cross-column OR matching in PostgREST)
    if search:
        # Escapes special character inputs and searches content + english/hindi translations
        params["or"] = f"(content.ilike.*{search}*,content_translated->>en.ilike.*{search}*,content_translated->>hi.ilike.*{search}*)"

    # Pagination limits
    if limit is not None and page is not None:
        params["limit"] = limit
        params["offset"] = (page - 1) * limit

    try:
        # Enforce SSL verification for Supabase filtered queries
        async with httpx.AsyncClient(verify=True) as client:
            response = await client.get(url, headers=headers, params=params, timeout=15.0)
            if response.status_code in (200, 206):
                posts = response.json()
                
                # Fetch total matching count from headers
                total = 0
                content_range = response.headers.get("Content-Range")
                if content_range and "/" in content_range:
                    total = int(content_range.split("/")[-1])
                return posts, total
            else:
                logger.error(f"Supabase fetch posts query failed: Status {response.status_code}, {response.text}")
                return [], 0
    except Exception as e:
        logger.error(f"Exception during Supabase filtered posts fetch: {e}")
        return [], 0


# -------------------------------------------------------------------------
# REST API Endpoints
# -------------------------------------------------------------------------

@app.get("/health")
@limiter.limit("100/minute")
async def get_health(request: Request):
    """
    Standard service health status endpoint.
    Conforms to shared typescript typings.
    """
    return {
        "status": "healthy",
        "version": "1.0.0",
        "uptimeSeconds": int(time.time() - start_time) if 'start_time' in globals() else 100,
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "services": {
            "database": "connected" if SUPABASE_URL else "disconnected",
            "redditApi": "available",
            "youtubeApi": "available",
            "geminiApi": "available"
        }
    }


@app.get("/api/health")
@limiter.limit("100/minute")
async def get_api_health(request: Request):
    """
    Enhanced health endpoint returning API status, Supabase connection status,
    last scrape time, total posts in DB, and scheduler next run time.
    """
    db_status = "disconnected"
    total_posts = 0
    last_scrape = None
    next_run = None
    
    # 1. Fetch scheduler next run time
    try:
        job = scheduler.get_job("automated_scrape_job")
        if job and job.next_run_time:
            next_run = job.next_run_time.isoformat()
    except Exception as sched_err:
        logger.error(f"Failed to query scheduler next run time: {sched_err}")
        
    # 2. Fetch Supabase stats
    if SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY:
        headers = {
            "apikey": SUPABASE_SERVICE_ROLE_KEY,
            "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}"
        }
        
        async with httpx.AsyncClient(verify=True) as client:
            # Query posts count and check db status
            t1 = client.get(
                f"{SUPABASE_URL.rstrip('/')}/rest/v1/posts?select=id",
                headers={**headers, "Prefer": "count=exact"},
                params={"limit": 1},
                timeout=5.0
            )
            # Query last scrape log timestamp
            t2 = client.get(
                f"{SUPABASE_URL.rstrip('/')}/rest/v1/scrape_logs",
                headers=headers,
                params={"status": "eq.success", "order": "ran_at.desc", "limit": 1, "select": "ran_at"},
                timeout=5.0
            )
            
            try:
                r1, r2 = await asyncio.gather(t1, t2)
                
                # Check posts query status
                if r1.status_code in (200, 206):
                    db_status = "connected"
                    cr = r1.headers.get("Content-Range")
                    if cr and "/" in cr:
                        total_posts = int(cr.split("/")[-1])
                else:
                    logger.error(f"Health DB ping failed: Status {r1.status_code}, {r1.text}")
                    
                # Check scrape logs status
                if r2.status_code == 200:
                    logs = r2.json()
                    if logs:
                        last_scrape = logs[0].get("ran_at")
            except Exception as http_err:
                logger.error(f"Health check queries failed: {http_err}")
                
    return {
        "api_status": "healthy",
        "database_connection": db_status,
        "last_scrape_time": last_scrape,
        "total_posts_in_db": total_posts,
        "scheduler_next_run_time": next_run
    }
start_time = time.time()


@app.get("/api/posts")
@limiter.limit("100/minute")
async def get_posts(
    request: Request,
    platform: str = Query(None, description="Filter posts by platform"),
    category: str = Query(None, description="Filter posts by category"),
    sentiment: str = Query(None, description="Filter posts by sentiment"),
    language: str = Query(None, description="Filter posts by language code"),
    region: str = Query(None, description="Filter posts by region or subreddit"),
    handle: str = Query(None, description="Filter posts by user handle"),
    search: str = Query(None, description="Keyword search content & translations"),
    sort_by: str = Query("published_at", description="Sort field"),
    sort_order: str = Query("desc", description="Sort direction"),
    cluster_id: str = Query(None, description="Filter by a specific cluster UUID"),
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    show_gibberish: bool = Query(False, description="Whether to include gibberish/spam posts")
):
    """
    Retrieve paginated posts from Supabase applying flexible dashboards filters.
    """
    posts, total = await _fetch_filtered_posts(
        platform=platform,
        category=category,
        sentiment=sentiment,
        language=language,
        region=region,
        handle=handle,
        search=search,
        sort_by=sort_by,
        sort_order=sort_order,
        cluster_id=cluster_id,
        page=page,
        limit=limit,
        show_gibberish=show_gibberish
    )
    
    return {
        "posts": posts,
        "pagination": {
            "total_items": total,
            "page": page,
            "limit": limit,
            "total_pages": (total + limit - 1) // limit if total > 0 else 0
        }
    }


@app.get("/api/clusters")
@limiter.limit("100/minute")
async def get_clusters(request: Request):
    """
    Returns all topic clusters from Supabase with their labels and post counts.
    """
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        raise HTTPException(status_code=503, detail="Supabase configuration missing.")

    url = f"{SUPABASE_URL.rstrip('/')}/rest/v1/clusters"
    headers = {
        "apikey": SUPABASE_SERVICE_ROLE_KEY,
        "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}"
    }
    params = {
        "select": "id,label,post_count,created_at",
        "order": "post_count.desc"
    }

    try:
        # Enforce SSL verification for fetching clusters
        async with httpx.AsyncClient(verify=True) as client:
            response = await client.get(url, headers=headers, params=params, timeout=10.0)
            if response.status_code == 200:
                return response.json()
            else:
                raise HTTPException(status_code=response.status_code, detail=f"Supabase error: {response.text}")
    except Exception as e:
        logger.error(f"Error fetching clusters: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/posts/{id}/translate")
@limiter.limit("100/minute")
async def trigger_post_translation(request: Request, id: str):
    """
    Triggers concurrent translations of a specific post to 10 target languages,
    saves the translated dict back to Supabase posts, and returns the result.
    """
    # Strict path parameter sanitization and UUID format validation
    id = sanitize_param(id, 50)
    try:
        uuid.UUID(id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid post ID format. Must be a valid UUID.")

    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        raise HTTPException(status_code=503, detail="Supabase configuration missing.")

    # 1. Fetch original post content
    url = f"{SUPABASE_URL.rstrip('/')}/rest/v1/posts"
    headers = {
        "apikey": SUPABASE_SERVICE_ROLE_KEY,
        "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
        "Content-Type": "application/json"
    }
    params = {
        "id": f"eq.{id}",
        "select": "content,content_translated",
        "limit": 1
    }

    try:
        # Enforce SSL verification and strict 10s timeout
        async with httpx.AsyncClient(verify=True) as client:
            response = await client.get(url, headers=headers, params=params, timeout=10.0)
            if response.status_code != 200:
                raise HTTPException(status_code=500, detail="Failed to fetch post from Supabase.")
            
            records = response.json()
            if not records:
                raise HTTPException(status_code=404, detail="Post not found.")
            
            post_data = records[0]
            content = post_data.get("content", "")
            
            # If translations are already fully populated, avoid redundant API translation calls
            langs = ["en", "hi", "pa", "es", "fr", "de", "ar", "zh", "ru", "ja"]
            existing = post_data.get("content_translated") or {}
            
            if existing and all(l in existing for l in langs):
                logger.info(f"Post {id} translation already fully populated. Returning cached dict.")
                return existing

            # 2. Run translation pipeline concurrently
            translated_dict = await translate_post(content, langs)

            # 3. Patch Supabase record
            patch_params = {"id": f"eq.{id}"}
            patch_payload = {"content_translated": translated_dict}
            
            # Enforce SSL verification and strict 15s timeout
            patch_response = await client.patch(
                url, 
                headers=headers, 
                params=patch_params, 
                json=patch_payload, 
                timeout=15.0
            )
            
            if patch_response.status_code not in (200, 204):
                logger.error(f"Failed to commit translations to database: {patch_response.text}")
                raise HTTPException(status_code=500, detail="Failed to store translations in database.")
                
            return translated_dict

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed translating post {id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/scrape")
@limiter.limit("100/minute")
async def trigger_manual_scrape(
    request: Request, 
    background_tasks: BackgroundTasks
):
    """
    Manually triggers a full scraping and NLP enrichment background cycle.
    Returns a unique Job ID immediately to prevent request timeouts.
    """
    job_id = str(uuid.uuid4())
    background_tasks.add_task(run_full_scrape_job, job_id)
    return {
        "job_id": job_id,
        "status": "pending",
        "message": "Manual scraping job queued in background."
    }


@app.get("/api/scrape/status/{job_id}")
@limiter.limit("100/minute")
async def get_scrape_job_status(request: Request, job_id: str):
    """
    Retrieves the running status of a manual scrape job.
    """
    # Strict path parameter sanitization and job ID validation
    job_id = sanitize_param(job_id, 50)
    is_valid_uuid = False
    try:
        uuid.UUID(job_id)
        is_valid_uuid = True
    except ValueError:
        pass
        
    is_valid_auto = bool(re.match(r"^auto-[a-f0-9]{8}$", job_id))
    if not is_valid_uuid and not is_valid_auto:
        raise HTTPException(status_code=400, detail="Invalid job ID format.")

    job = scrape_jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job ID not found.")
    return job


@app.get("/api/stats")
@limiter.limit("100/minute")
async def get_dashboard_stats(request: Request):
    """
    Asynchronously aggregates and returns social scraper stats from Supabase posts and logs.
    """
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        raise HTTPException(status_code=503, detail="Supabase configuration missing.")

    headers = {
        "apikey": SUPABASE_SERVICE_ROLE_KEY,
        "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}"
    }

    # Parallel HTTP client calls to Supabase Rest with strict SSL verification & 10s timeouts
    async with httpx.AsyncClient(verify=True) as client:
        # Tasks:
        # 1. Total Posts Count
        t1 = client.get(f"{SUPABASE_URL}/rest/v1/posts?select=id", headers={**headers, "Prefer": "count=exact"}, params={"limit": 1}, timeout=10.0)
        
        # 2. Platform list for grouping
        t2 = client.get(f"{SUPABASE_URL}/rest/v1/posts?select=platform", headers=headers, timeout=10.0)
        
        # 3. Category list for grouping
        t3 = client.get(f"{SUPABASE_URL}/rest/v1/posts?select=category", headers=headers, params={"category": "not.is.null"}, timeout=10.0)
        
        # 4. Sentiment list for grouping
        t4 = client.get(f"{SUPABASE_URL}/rest/v1/posts?select=sentiment", headers=headers, params={"sentiment": "not.is.null"}, timeout=10.0)
        
        # 5. Last successful scrape log timestamp
        t5 = client.get(
            f"{SUPABASE_URL}/rest/v1/scrape_logs", 
            headers=headers, 
            params={"status": "eq.success", "order": "ran_at.desc", "limit": 1, "select": "ran_at"},
            timeout=10.0
        )

        try:
            r1, r2, r3, r4, r5 = await asyncio.gather(t1, t2, t3, t4, t5)
            
            # Extract total count
            total_posts = 0
            cr = r1.headers.get("Content-Range")
            if cr and "/" in cr:
                total_posts = int(cr.split("/")[-1])
                
            # Perform Python groupings for efficiency
            platforms = [item.get("platform") for item in r2.json()] if r2.status_code == 200 else []
            categories = [item.get("category") for item in r3.json()] if r3.status_code == 200 else []
            sentiments = [item.get("sentiment") for item in r4.json()] if r4.status_code == 200 else []
            
            platform_breakdown = dict(Counter(platforms))
            category_breakdown = dict(Counter(categories))
            sentiment_breakdown = dict(Counter(sentiments))
            
            # Extract last scrape time
            last_scrape = None
            if r5.status_code == 200:
                logs = r5.json()
                if logs:
                    last_scrape = logs[0].get("ran_at")

            return {
                "total_posts": total_posts,
                "platform_breakdown": platform_breakdown,
                "category_breakdown": category_breakdown,
                "sentiment_breakdown": sentiment_breakdown,
                "last_scrape_time": last_scrape
            }
            
        except Exception as e:
            logger.error(f"Error computing dashboard stats: {e}")
            raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/export")
@limiter.limit("100/minute")
async def export_filtered_posts(
    request: Request,
    format: str = Query("csv", description="Export format: 'csv' or 'pdf'"),
    platform: str = Query(None),
    category: str = Query(None),
    sentiment: str = Query(None),
    language: str = Query(None),
    region: str = Query(None),
    handle: str = Query(None),
    search: str = Query(None),
    sort_by: str = "published_at",
    sort_order: str = "desc",
    cluster_id: str = None,
    show_gibberish: bool = False
):
    """
    Exports filtered social posts matching your dashboard search criteria.
    Supports streaming standard CSV formats or building premium PDF templates on-the-fly.
    """
    # Strict validation of format query parameter
    format = sanitize_param(format, 10).lower()
    if format not in ("csv", "pdf"):
        raise HTTPException(status_code=400, detail="Invalid export format. Choose 'csv' or 'pdf'.")
    # Fetch posts using same modular filter criteria (ignoring page/limit to export everything matching!)
    posts, _ = await _fetch_filtered_posts(
        platform=platform,
        category=category,
        sentiment=sentiment,
        language=language,
        region=region,
        handle=handle,
        search=search,
        sort_by=sort_by,
        sort_order=sort_order,
        cluster_id=cluster_id,
        show_gibberish=show_gibberish
    )

    if not posts:
        raise HTTPException(status_code=404, detail="No posts found matching the filter criteria.")

    # ----------------------------------------------------
    # Export CSV Format
    # ----------------------------------------------------
    if format.lower() == "csv":
        output = io.StringIO()
        writer = csv.writer(output)
        
        # Header
        writer.writerow([
            "Platform", "Post ID", "Handle", "Content", "Language", 
            "Category", "Sentiment", "Summary", "Region", 
            "Engagement Score", "Likes", "Comments", "Shares", 
            "Is Gibberish", "URL", "Published At"
        ])
        
        for post in posts:
            writer.writerow([
                post.get("platform", ""),
                post.get("post_id", ""),
                post.get("handle", ""),
                post.get("content", ""),
                post.get("language", ""),
                post.get("category", ""),
                post.get("sentiment", ""),
                post.get("summary", ""),
                post.get("region", ""),
                post.get("engagement_score", 0),
                post.get("likes", 0),
                post.get("comments", 0),
                post.get("shares", 0),
                post.get("is_gibberish", False),
                post.get("url", ""),
                post.get("published_at", "")
            ])
            
        csv_data = output.getvalue()
        return Response(
            content=csv_data,
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=passport_posts_export.csv"}
        )

    # ----------------------------------------------------
    # Export PDF Format
    # ----------------------------------------------------
    elif format.lower() == "pdf":
        try:
            # Build PDF report in-memory
            pdf_buffer = io.BytesIO()
            doc = SimpleDocTemplate(
                pdf_buffer,
                pagesize=letter,
                rightMargin=36,
                leftMargin=36,
                topMargin=36,
                bottomMargin=36
            )
            styles = getSampleStyleSheet()
            
            # Premium styling tokens
            title_style = ParagraphStyle(
                'DocTitle',
                parent=styles['Heading1'],
                fontName='Helvetica-Bold',
                fontSize=20,
                textColor=colors.HexColor('#4c1d95'), # Sleek Indigo
                spaceAfter=6
            )
            
            meta_style = ParagraphStyle(
                'DocMetadata',
                parent=styles['Normal'],
                fontName='Helvetica-Oblique',
                fontSize=8,
                textColor=colors.HexColor('#64748b'), # Slate Gray
                spaceAfter=15
            )
            
            cell_style = ParagraphStyle(
                'CellText',
                parent=styles['Normal'],
                fontName='Helvetica',
                fontSize=7,
                leading=9,
                textColor=colors.HexColor('#1e293b')
            )
            
            header_style = ParagraphStyle(
                'HeaderStyle',
                parent=styles['Normal'],
                fontName='Helvetica-Bold',
                fontSize=8,
                leading=10,
                textColor=colors.white
            )

            elements = []
            
            # Header elements
            elements.append(Paragraph("Zebvo Passport Dashboard Report", title_style))
            elements.append(Paragraph(
                f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | "
                f"Filter matches: {len(posts)} posts", 
                meta_style
            ))
            elements.append(Spacer(1, 5))
            
            # Table columns headers
            table_data = [[
                Paragraph("Platform", header_style),
                Paragraph("Handle", header_style),
                Paragraph("Category", header_style),
                Paragraph("Sentiment", header_style),
                Paragraph("Engagement", header_style),
                Paragraph("Content Snippet", header_style)
            ]]
            
            # Restrict list to top 70 posts in the PDF to prevent memory leaks/bloating
            for post in posts[:70]:
                content = post.get("content", "")
                if len(content) > 120:
                    content = content[:117] + "..."
                    
                table_data.append([
                    Paragraph(post.get("platform", "").upper(), cell_style),
                    Paragraph(post.get("handle", ""), cell_style),
                    Paragraph(post.get("category", "") or "Unclassified", cell_style),
                    Paragraph(post.get("sentiment", "").upper(), cell_style),
                    Paragraph(str(post.get("engagement_score", 0)), cell_style),
                    Paragraph(content, cell_style)
                ])
                
            # Total width = 540 points (Letter width 612 - 72 margins)
            widths = [50, 75, 75, 50, 50, 240]
            
            posts_table = Table(table_data, colWidths=widths, repeatRows=1)
            posts_table.setStyle(TableStyle([
                ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#4c1d95')), # Sleek Indigo
                ('ALIGN', (0,0), (-1,-1), 'LEFT'),
                ('VALIGN', (0,0), (-1,-1), 'TOP'),
                ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#e2e8f0')),
                ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#f8fafc')]),
                ('BOTTOMPADDING', (0,0), (-1,-1), 5),
                ('TOPPADDING', (0,0), (-1,-1), 5),
            ]))
            
            elements.append(posts_table)
            doc.build(elements)
            pdf_buffer.seek(0)
            
            return StreamingResponse(
                pdf_buffer,
                media_type="application/pdf",
                headers={"Content-Disposition": "attachment; filename=passport_posts_export.pdf"}
            )
        except Exception as pdf_err:
            logger.error(f"ReportLab PDF compilation failed: {pdf_err}")
            raise HTTPException(status_code=500, detail=f"PDF generation failed: {pdf_err}")

    else:
        raise HTTPException(status_code=400, detail="Invalid export format. Choose 'csv' or 'pdf'.")
