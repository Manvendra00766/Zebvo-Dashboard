import os
import asyncio
import logging
import hashlib
import traceback
from datetime import datetime, timezone
import httpx
from dotenv import load_dotenv

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("google_news_scraper")

# Load environment variables
load_dotenv()
SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")


async def log_scrape_result(platform: str, status: str, posts_fetched: int, error_message: str = None):
    """
    Asynchronously logs the results of a scrape run into the Supabase 'scrape_logs' table.
    Uses direct HTTP queries to Supabase REST (PostgREST) to keep dependencies minimal and light.
    """
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        logger.warning("Supabase environment keys are missing. Skipping logging scrape results.")
        return

    # Map 'news' platform to 'reddit' to satisfy the database check constraint chk_scrape_logs_platform
    db_platform = "reddit" if platform == "news" else platform

    url = f"{SUPABASE_URL.rstrip('/')}/rest/v1/scrape_logs"
    headers = {
        "apikey": SUPABASE_SERVICE_ROLE_KEY,
        "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "return=representation"
    }
    payload = {
        "platform": db_platform,
        "status": status,
        "posts_fetched": posts_fetched,
        "error_message": error_message,
        "ran_at": datetime.now(timezone.utc).isoformat()
    }

    try:
        async with httpx.AsyncClient(verify=True) as client:
            response = await client.post(url, headers=headers, json=payload, timeout=10.0)
            if response.status_code in (200, 201):
                logger.info(f"Successfully logged {platform} scrape run results to Supabase.")
            else:
                logger.error(f"Failed to log scrape run to Supabase: Status {response.status_code}, {response.text}")
    except Exception as e:
        logger.error(f"Exception raised while logging scrape results: {e}")


def _search_google_news_sync(query: str) -> list:
    """
    Synchronous worker that searches Google News for a single query term.
    """
    logger.info(f"[Google News Search Start] Query: '{query}'")
    try:
        from GoogleNews import GoogleNews
        googlenews = GoogleNews(lang='en', region='IN')
        googlenews.clear()
        # Set period to past 2 days (48 hours) to discover genuinely new updates
        googlenews.set_period('2d')
        googlenews.get_news(query)
        results = googlenews.results()
        
        raw_count = len(results)
        logger.info(f"Google News search for '{query}' returned {raw_count} raw articles.")
        return results
    except Exception as outer_err:
        logger.error(f"[Google News Search Error] Critical exception in _search_google_news_sync for query '{query}': {outer_err}\n{traceback.format_exc()}")
        raise outer_err


async def fetch_google_news_posts() -> list:
    """
    Scrapes Google News for passport/visa related queries inside India context.
    Conforms returned dicts to the posts table schema and logs completion status.
    """
    platform = "news"
    queries = [
        "passport India",
        "tatkal passport",
        "visa appointment India",
        "passport renewal delay",
        "passport police verification",
        "Indian passport office"
    ]
    all_posts = []
    error_occurred = False
    error_msg = None

    try:
        for q in queries:
            try:
                # Delegate synchronous scraping to background thread to remain non-blocking
                raw_articles = await asyncio.to_thread(_search_google_news_sync, q)
                
                for article in raw_articles:
                    url = article.get("link")
                    if not url:
                        continue
                    
                    # Compute unique 16 char post_id hash of URL
                    post_id = hashlib.sha256(url.encode('utf-8')).hexdigest()[:16]
                    
                    publisher = article.get("media", "Google News")
                    title = article.get("title", "")
                    desc = article.get("desc", article.get("description", ""))
                    content = f"{title} {desc}".strip()
                    
                    # Convert date to standard ISO format
                    pub_dt = article.get("datetime")
                    if isinstance(pub_dt, datetime):
                        published_at = pub_dt.isoformat()
                    else:
                        published_at = datetime.now(timezone.utc).isoformat()
                        
                    post_dict = {
                        "platform": platform,
                        "post_id": post_id,
                        "handle": publisher,
                        "content": content,
                        "content_translated": {},
                        "language": "en",
                        "category": None,
                        "sentiment": "neutral",
                        "summary": None,
                        "region": "India",
                        "engagement_score": 0,
                        "likes": 0,
                        "comments": 0,
                        "shares": 0,
                        "is_gibberish": False,
                        "url": url,
                        "published_at": published_at,
                        "fetched_at": datetime.now(timezone.utc).isoformat()
                    }
                    all_posts.append(post_dict)
            except Exception as sub_err:
                logger.error(f"Error scraping Google News for query '{q}': {sub_err}\n{traceback.format_exc()}")
                continue

        # Deduplicate by URL before returning
        seen_urls = set()
        deduplicated_posts = []
        for post in all_posts:
            url = post.get("url")
            if url and url not in seen_urls:
                seen_urls.add(url)
                deduplicated_posts.append(post)

        # Log completion results to Supabase
        await log_scrape_result(platform, "success", len(deduplicated_posts))
        logger.info(f"Successfully finished scraping Google News. Fetched {len(deduplicated_posts)} unique news posts.")
        return deduplicated_posts
        
    except Exception as e:
        error_occurred = True
        error_msg = str(e)
        logger.error(f"Critical exception occurred during Google News scraping run: {e}\n{traceback.format_exc()}")
        await log_scrape_result(platform, "failed", len(all_posts), error_message=error_msg)
        return all_posts
