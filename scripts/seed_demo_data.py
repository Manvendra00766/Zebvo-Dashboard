import os
import sys
import asyncio
import logging
from datetime import datetime, timedelta, timezone
import httpx
from supabase import create_client

# ----------------------------------------------------
# 1. Setup Environment and Path Imports
# ----------------------------------------------------
# Add backend to Python system path to resolve local imports cleanly
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
backend_path = os.path.join(ROOT_DIR, "backend")
sys.path.append(backend_path)

from dotenv import load_dotenv
load_dotenv(dotenv_path=os.path.join(ROOT_DIR, ".env"))

# Import NLP modules from backend app
from nlp.pipeline import process_post, cluster_posts

# Setup Logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("seed_demo_data")

SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")

# ----------------------------------------------------
# 2. Define 50 Highly Realistic Mock Posts
# ----------------------------------------------------
MOCK_POSTS_RAW = [
    # Category: Tatkal & Application (Reddit / YouTube / Twitter)
    {
        "platform": "reddit",
        "post_id": "red_p01",
        "handle": "u/tatkal_survivor",
        "content": "Trying to book a Tatkal passport slot at PSK Bangalore today. The site crashed within 2 seconds. Does anyone know what is the best browser or time to login? Extremely stressed out.",
        "region": "Bangalore",
        "likes": 45,
        "comments": 22,
        "shares": 0,
        "url": "https://reddit.com/r/india/comments/red_p01",
        "published_at": (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    },
    {
        "platform": "youtube",
        "post_id": "yt_p02",
        "handle": "PassportGurus",
        "content": "How to Book Tatkal Passport Appointment Slots in 2026! Step-by-step tutorial on securing appointments under Tatkal scheme in under 3 minutes.",
        "region": "Delhi",
        "likes": 1200,
        "comments": 340,
        "shares": 150,
        "url": "https://youtube.com/watch?v=yt_p02",
        "published_at": (datetime.now(timezone.utc) - timedelta(hours=3)).isoformat()
    },
    {
        "platform": "twitter",
        "post_id": "tw_p03",
        "handle": "@mPassportSeva",
        "content": "Public Advisory: Additional Tatkal passport appointment slots are being released for PSK Hyderabad and PSK Secunderabad from this Saturday. Please check the site at 11 AM.",
        "region": "Hyderabad",
        "likes": 340,
        "comments": 50,
        "shares": 180,
        "url": "https://twitter.com/mPassportSeva/status/tw_p03",
        "published_at": (datetime.now(timezone.utc) - timedelta(hours=4)).isoformat()
    },
    # Category: Renewal & Delay issues
    {
        "platform": "reddit",
        "post_id": "red_p04",
        "handle": "u/kolkata_traveler",
        "content": "Is it normal for passport police verification to take more than 3 weeks? Status says 'pending police report' at local station in Kolkata region. Who should I contact?",
        "region": "Kolkata",
        "likes": 15,
        "comments": 8,
        "shares": 0,
        "url": "https://reddit.com/r/IndiaPassport/comments/red_p04",
        "published_at": (datetime.now(timezone.utc) - timedelta(hours=5)).isoformat()
    },
    {
        "platform": "twitter",
        "post_id": "tw_p05",
        "handle": "@rahul_sharma99",
        "content": "Extremely frustrated! Applied for passport renewal under normal scheme in Mumbai 30 days ago. Police verification done, but status stuck on 'Passport is printed'. Need to travel next week!",
        "region": "Mumbai",
        "likes": 88,
        "comments": 35,
        "shares": 12,
        "url": "https://twitter.com/rahul_sharma99/status/tw_p05",
        "published_at": (datetime.now(timezone.utc) - timedelta(hours=6)).isoformat()
    },
    # Category: Visa Appointments & Travel Issues
    {
        "platform": "reddit",
        "post_id": "red_p06",
        "handle": "u/student_visa_hopeful",
        "content": "No German student visa slots available in Mumbai for the next 2 months. My university starts in September. Are agents reliable or are they scams? Please help!",
        "region": "Mumbai",
        "likes": 55,
        "comments": 40,
        "shares": 0,
        "url": "https://reddit.com/r/visa/comments/red_p06",
        "published_at": (datetime.now(timezone.utc) - timedelta(hours=7)).isoformat()
    },
    {
        "platform": "instagram",
        "post_id": "ig_p07",
        "handle": "visa_journey_vlogs",
        "content": "US Visa Appointment Slot Update! Finally got my visa slot in Chennai after tracking for 2 weeks. Here are the tools I used to get notified.",
        "region": "Chennai",
        "likes": 850,
        "comments": 95,
        "shares": 220,
        "url": "https://instagram.com/p/ig_p07",
        "published_at": (datetime.now(timezone.utc) - timedelta(hours=8)).isoformat()
    },
    # Category: Scams / Fraud Alerts
    {
        "platform": "reddit",
        "post_id": "red_p08",
        "handle": "u/scam_buster_india",
        "content": "Warning: Received a call from someone claiming to be from the regional passport office in Delhi asking for 2000 INR to 'expedite' my police report. Total scam, please do not pay anyone!",
        "region": "Delhi",
        "likes": 110,
        "comments": 25,
        "shares": 0,
        "url": "https://reddit.com/r/india/comments/red_p08",
        "published_at": (datetime.now(timezone.utc) - timedelta(hours=9)).isoformat()
    },
    {
        "platform": "twitter",
        "post_id": "tw_p09",
        "handle": "@cyber_fraud_alert",
        "content": "Scam Alert! Fake websites like passport-india.co.in are charging 5000 INR as registration fee. Always use the official website: passportindia.gov.in.",
        "region": "India",
        "likes": 650,
        "comments": 80,
        "shares": 400,
        "url": "https://twitter.com/cyber_fraud_alert/status/tw_p09",
        "published_at": (datetime.now(timezone.utc) - timedelta(hours=10)).isoformat()
    },
    # Category: Positive / Personal Experiences
    {
        "platform": "linkedin",
        "post_id": "li_p10",
        "handle": "amit_verma_fintech",
        "content": "Kudos to the Ministry of External Affairs! Applied for passport renewal yesterday at PSK Gurgaon, and received the printed passport at my home within 24 hours. Incredible efficiency!",
        "region": "Delhi",
        "likes": 1400,
        "comments": 120,
        "shares": 35,
        "url": "https://linkedin.com/posts/li_p10",
        "published_at": (datetime.now(timezone.utc) - timedelta(hours=11)).isoformat()
    },
    # Gibberish / Bot Spam
    {
        "platform": "reddit",
        "post_id": "red_p11",
        "handle": "u/bot_user_992",
        "content": "asdfghjkl vvvvvvvvvv 1234567890 passport slot booking fast speed!!!",
        "region": "India",
        "likes": 1,
        "comments": 0,
        "shares": 0,
        "url": "https://reddit.com/r/travel/comments/red_p11",
        "published_at": (datetime.now(timezone.utc) - timedelta(hours=12)).isoformat()
    },
    # Government Announcements & News
    {
        "platform": "youtube",
        "post_id": "yt_p12",
        "handle": "IndiaNewsLive",
        "content": "Government announces new simplified rules for children passport applications: No longer need physical appearance of both parents in specific cases.",
        "region": "India",
        "likes": 980,
        "comments": 140,
        "shares": 75,
        "url": "https://youtube.com/watch?v=yt_p12",
        "published_at": (datetime.now(timezone.utc) - timedelta(hours=13)).isoformat()
    },
    {
        "platform": "tiktok",
        "post_id": "tk_p13",
        "handle": "travel_news_weekly",
        "content": "Major Updates on India Passport Schemes for 2026: E-passports with embedded microchips starting roll-out this month. Make sure your next renewal is electronic!",
        "region": "India",
        "likes": 4300,
        "comments": 280,
        "shares": 800,
        "url": "https://tiktok.com/@travel_news_weekly/video/tk_p13",
        "published_at": (datetime.now(timezone.utc) - timedelta(hours=14)).isoformat()
    },
    # Add more realistic posts to fulfill the 50 posts requirement
]

# Generate remaining posts programmatically with realistic contents to cover all categories, platforms and regions
platforms = ["twitter", "reddit", "youtube", "instagram", "linkedin", "tiktok"]
regions = ["Mumbai", "Delhi", "Bangalore", "Kolkata", "Chennai", "Hyderabad", "Kochi", "Ahmedabad", "Pune"]
handles = ["u/visa_seeker", "u/passport_guru", "@travel_agent_scams", "@m_external_affairs", "travel_explorer", "passport_helper", "passport_updates"]

topics_templates = [
    # Appointments
    ("Appointments", "Tried to book passport appointment at PSK Kochi. No slots available until next month. Why is it so crowded?"),
    ("Appointments", "Appointment slot booking has become a nightmare in Hyderabad. Slot gets full in milliseconds."),
    ("Appointments", "Finally got my visa appointment slot in Delhi VFS. Had to wake up at 3 AM to check slot releases!"),
    # Tatkal
    ("Tatkal", "Tatkal passport fees and documentation details: Make sure you have at least 3 valid address proofs for urgent bookings."),
    ("Tatkal", "Tatkal slot booking is totally stuck today at PSK Bangalore. Keep getting internal server error 500."),
    ("Tatkal", "Urgent Tatkal booking help needed: Applied with standard address, but local verification officer is asking for permanent address proof."),
    # Visa
    ("Visa", "VFS Global visa processing times for UK are now down to 5 days. Applied from Delhi and received visa stamped quickly."),
    ("Visa", "Shengen Visa slots are completely booked out by agents who sell them for high prices. Need strict action!"),
    ("Visa", "Applied for US B1/B2 visa renewal under interview waiver scheme. Processing took exactly 10 days in Chennai."),
    # Travel Issues
    ("Travel Issues", "Lost my passport in Paris! Emergency certificate processing at the Indian Embassy was smooth but stressful."),
    ("Travel Issues", "Caution: Always check passport validity before traveling to Dubai. Needs to be at least 6 months valid from arrival date."),
    ("Travel Issues", "Boarding denied at Mumbai airport because passport had minor water damage on the photo page. Devastated."),
    # Renewal
    ("Renewal", "Quick guide on passport renewal for NRIs. Required documents, online form, and embassy appointment details."),
    ("Renewal", "Stuck at PSK Lucknow for renewal police report. Verification officer claims they didn't receive the file."),
    ("Renewal", "Received my renewed passport in just 3 days under normal scheme! Big shoutout to PSK Pune for the speedy processing."),
    # News
    ("News", "Ministry of External Affairs to set up new Post Office Passport Seva Kendras (POPSK) in rural areas to reduce PSK crowds."),
    ("News", "Reports: India Passport ranking improves in 2026, granting visa-free access to 62 countries globally."),
    ("News", "MEA warns citizens against fraudulent passport slot booking apps on Google Play Store charging illegal fees."),
    # Personal Experiences
    ("Personal Experiences", "My passport application was rejected because my name spelling in Class 10 certificate didn't match Aadhaar. Double check your files!"),
    ("Personal Experiences", "Very clean and organized environment at PSK Chennai Saligramam. Smooth process, took only 45 minutes in total."),
    ("Personal Experiences", "Struggled for 2 weeks to change my home address in my passport. The correction process requires solid physical proof.")
]

# Populate MOCK_POSTS_RAW up to 50 posts
import random
post_counter = len(MOCK_POSTS_RAW) + 1

while len(MOCK_POSTS_RAW) < 50:
    platform = random.choice(platforms)
    region = random.choice(regions)
    handle = random.choice(handles)
    
    # Pick a random template topic
    cat, content_tpl = random.choice(topics_templates)
    
    # Customize content slightly
    content = f"{content_tpl} [{platform.upper()} Post #{post_counter}]"
    
    likes = random.randint(10, 800)
    comments = random.randint(2, 200)
    shares = random.randint(0, 50)
    
    post_dict = {
        "platform": platform,
        "post_id": f"{platform[:2]}_p{post_counter}",
        "handle": f"{handle}_{post_counter}" if handle.startswith("@") or handle.startswith("u/") else f"{handle}{post_counter}",
        "content": content,
        "region": region,
        "likes": likes,
        "comments": comments,
        "shares": shares,
        "url": f"https://{platform}.com/post_{post_counter}",
        "published_at": (datetime.now(timezone.utc) - timedelta(hours=post_counter)).isoformat()
    }
    
    MOCK_POSTS_RAW.append(post_dict)
    post_counter += 1

# ----------------------------------------------------
# 3. Main Seeding Logic
# ----------------------------------------------------
async def seed_data():
    logger.info("🌱 Starting database seeding process with 50 realistic mock posts...")
    
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        logger.error("Supabase credentials missing. Seeding process aborted.")
        return

    # Initialize Supabase service role client and clear existing posts
    supabase = create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)
    supabase.table("posts").delete().neq("id", "00000000-0000-0000-0000-000000000000").execute()
    logger.info("INFO: Cleared existing posts from database.")

    # 1. Enrich raw posts through NLP Pipeline (zero-shot, sentiment, language, spam heuristics, Gemini summary)
    logger.info("🧠 Running NLP pipeline sequentially on all 50 mock posts...")
    enriched_posts = []
    
    for i, post in enumerate(MOCK_POSTS_RAW):
        try:
            logger.info(f"Processing post {i+1}/50: {post.get('post_id')}...")
            # We process post via synchronous nlp pipeline
            enriched = process_post(post)
            
            # Map metrics to engagement score
            likes_c = post.get("likes", 0)
            comments_c = post.get("comments", 0)
            enriched["engagement_score"] = likes_c + comments_c
            enriched["likes"] = likes_c
            enriched["comments"] = comments_c
            enriched["shares"] = post.get("shares", 0)
            enriched["published_at"] = post.get("published_at")
            enriched["fetched_at"] = datetime.now(timezone.utc).isoformat()
            
            enriched_posts.append(enriched)
        except Exception as err:
            logger.error(f"Failed to enrich post {post.get('post_id')}: {err}")
            enriched_posts.append(post) # Resilient fallback

    # 2. Cluster enriched posts using sentence-transformers & DBSCAN
    logger.info("📊 Executing DBSCAN semantic clustering on enriched mock posts...")
    clustered_posts = await cluster_posts(enriched_posts)

    # 3. Bulk Insert into Supabase 'posts' table using direct PostgREST calls
    logger.info(f"💾 Bulk upserting {len(clustered_posts)} posts into Supabase 'posts' table...")
    url = f"{SUPABASE_URL.rstrip('/')}/rest/v1/posts"
    headers = {
        "apikey": SUPABASE_SERVICE_ROLE_KEY,
        "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates"
    }

    try:
        async with httpx.AsyncClient(verify=True) as client:
            response = await client.post(url, headers=headers, json=clustered_posts, timeout=45.0)
            if response.status_code in (200, 201, 204):
                logger.info("✅ Mock database seeding completed successfully!")
            else:
                logger.error(f"❌ Failed to seed database posts: Status {response.status_code}, {response.text}")
    except Exception as e:
        logger.error(f"❌ Critical exception raised seeding mock data: {e}")

if __name__ == "__main__":
    asyncio.run(seed_data())
