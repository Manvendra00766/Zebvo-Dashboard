import os
import asyncio
import logging
import traceback
from datetime import datetime, timedelta, timezone
import httpx
from dotenv import load_dotenv

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("youtube_scraper")

# Load environment variables
load_dotenv()
YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY", "")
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

    url = f"{SUPABASE_URL.rstrip('/')}/rest/v1/scrape_logs"
    headers = {
        "apikey": SUPABASE_SERVICE_ROLE_KEY,
        "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "return=representation"
    }
    payload = {
        "platform": platform,
        "status": status,
        "posts_fetched": posts_fetched,
        "error_message": error_message,
        "ran_at": datetime.now(timezone.utc).isoformat()
    }

    try:
        # Enforce SSL verification for security logging request
        async with httpx.AsyncClient(verify=True) as client:
            response = await client.post(url, headers=headers, json=payload, timeout=10.0)
            if response.status_code in (200, 201):
                logger.info(f"Successfully logged {platform} scrape run results to Supabase.")
            else:
                logger.error(f"Failed to log scrape run to Supabase: Status {response.status_code}, {response.text}")
    except Exception as e:
        logger.error(f"Exception raised while logging scrape results: {e}")


async def fetch_youtube_posts() -> list:
    """
    Queries the YouTube Data API v3 for multiple varied passport and visa-related search queries.
    Fetches snippets and statistics (viewCount, likeCount, commentCount) using highly optimized, batched HTTP calls.
    Conforms returned dicts to the posts table schema and logs completion status.
    """
    platform = "youtube"
    all_posts = []
    error_occurred = False
    error_msg = None

    if not YOUTUBE_API_KEY:
        error_msg = "YOUTUBE_API_KEY environment variable is missing."
        await log_scrape_result(platform, "failed", 0, error_message=error_msg)
        logger.error(error_msg)
        return []

    try:
        # Calculate RFC 3339 formatted time for exactly 24 hours ago
        time_24h_ago = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        logger.info(f"Initiating YouTube search since {time_24h_ago}...")

        # Varied search queries to prevent fetching identical results
        queries = [
            "passport India",
            "passport renewal delay",
            "tatkal passport 2025",
            "visa appointment India",
            "passport office experience",
            "Indian passport application",
            "passport police verification",
            "lost passport India replacement"
        ]

        # ----------------------------------------------------
        # 1. Search Videos
        # ----------------------------------------------------
        search_url = "https://www.googleapis.com/youtube/v3/search"
        video_ids = []
        snippet_cache = {}

        # Enable explicit SSL verification in the client constructor
        async with httpx.AsyncClient(verify=True) as client:
            for q in queries:
                logger.info(f"[YouTube Search Start] Query: '{q}'")
                search_params = {
                    "key": YOUTUBE_API_KEY,
                    "q": q,
                    "part": "snippet",
                    "type": "video",
                    "publishedAfter": time_24h_ago,
                    "maxResults": 25
                }
                
                try:
                    # Enforce strict 10s timeout limits on Search API calls
                    search_response = await client.get(search_url, params=search_params, timeout=10.0)
                    
                    # Log raw response status and item count before processing
                    raw_status = search_response.status_code
                    item_count = 0
                    search_data = {}
                    if raw_status == 200:
                        search_data = search_response.json()
                        item_count = len(search_data.get("items", []))
                    
                    logger.info(f"[YouTube Response] Query: '{q}' -> Status: {raw_status}, Raw Item Count: {item_count}")
                    
                    if raw_status == 200:
                        items = search_data.get("items", [])
                        for item in items:
                            vid_id = item.get("id", {}).get("videoId")
                            if vid_id and vid_id not in snippet_cache:
                                video_ids.append(vid_id)
                                snippet_cache[vid_id] = item.get("snippet", {})
                    else:
                        logger.error(f"YouTube Search for '{q}' returned status {search_response.status_code}: {search_response.text}")
                except Exception as query_err:
                    logger.error(f"Error querying YouTube for '{q}': {query_err}\n{traceback.format_exc()}")

            logger.info(f"Total unique YouTube videos fetched across all queries: {len(video_ids)}")

            if not video_ids:
                await log_scrape_result(platform, "success", 0)
                return []

            # ----------------------------------------------------
            # 2. Get Video Statistics (ViewCount, LikeCount, etc.)
            # ----------------------------------------------------
            # Chunk the list of unique video IDs into batches of 50 (YouTube API limit)
            video_items = []
            chunk_size = 50
            video_url = "https://www.googleapis.com/youtube/v3/videos"
            
            for i in range(0, len(video_ids), chunk_size):
                chunk_ids = video_ids[i:i + chunk_size]
                video_params = {
                    "key": YOUTUBE_API_KEY,
                    "part": "statistics",
                    "id": ",".join(chunk_ids)
                }
                
                try:
                    # Enforce strict 10s timeout limits on detail statistics API queries
                    video_response = await client.get(video_url, params=video_params, timeout=10.0)
                    if video_response.status_code == 200:
                        video_data = video_response.json()
                        video_items.extend(video_data.get("items", []))
                    else:
                        logger.error(f"YouTube Videos details request failed for chunk {i}: Status {video_response.status_code}, {video_response.text}")
                except Exception as detail_err:
                    logger.error(f"Exception during YouTube details query for chunk {i}: {detail_err}")

            # Compile details and statistics into database entities
            for vid_item in video_items:
                vid_id = vid_item.get("id")
                stats = vid_item.get("statistics", {})
                snippet = snippet_cache.get(vid_id, {})

                # Extract and cast stats safely
                views = int(stats.get("viewCount", 0))
                likes = int(stats.get("likeCount", 0))
                comments = int(stats.get("commentCount", 0))

                title = snippet.get("title", "")
                description = snippet.get("description", "")
                content = f"{title}\n{description}" if description else title

                post_dict = {
                    "platform": platform,
                    "post_id": vid_id,
                    "handle": snippet.get("channelTitle", "Unknown Channel"),
                    "content": content,
                    "content_translated": {},
                    "language": "en",
                    "category": None,
                    "sentiment": "neutral",
                    "summary": None,
                    "region": "India", # Contextually targeted search "passport India"
                    "engagement_score": views, # Mapped from viewCount as requested
                    "likes": likes,
                    "comments": comments,
                    "shares": 0,
                    "is_gibberish": False,
                    "url": f"https://youtube.com/watch?v={vid_id}",
                    "published_at": snippet.get("publishedAt"),
                    "fetched_at": datetime.now(timezone.utc).isoformat()
                }
                all_posts.append(post_dict)

        # Log completion log success
        await log_scrape_result(platform, "success", len(all_posts))
        logger.info(f"Successfully finished scraping YouTube. Fetched {len(all_posts)} videos.")

    except Exception as e:
        error_occurred = True
        error_msg = str(e)
        logger.error(f"Critical exception occurred during YouTube scraping run: {e}")
        await log_scrape_result(platform, "failed", len(all_posts), error_message=error_msg)

    return all_posts
