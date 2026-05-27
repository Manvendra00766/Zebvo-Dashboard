import os
import re
import uuid
import logging
from collections import Counter
import httpx
import numpy as np

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("nlp_pipeline")

# Load environment variables
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")

# -------------------------------------------------------------------------
# Lazy Loading Hugging Face Pipelines
# -------------------------------------------------------------------------
_classifier = None
_sentiment_analyzer = None
_embedder = None


def get_classifier():
    """
    Lazy-loads the zero-shot classification pipeline.
    """
    global _classifier
    if _classifier is None:
        from transformers import pipeline
        logger.info("Loading Hugging Face zero-shot classification model (facebook/bart-large-mnli)...")
        _classifier = pipeline("zero-shot-classification", model="facebook/bart-large-mnli")
    return _classifier


def get_sentiment_analyzer():
    """
    Lazy-loads the sentiment analysis pipeline.
    """
    global _sentiment_analyzer
    if _sentiment_analyzer is None:
        from transformers import pipeline
        logger.info("Loading Hugging Face sentiment model (cardiffnlp/twitter-roberta-base-sentiment-latest)...")
        _sentiment_analyzer = pipeline("sentiment-analysis", model="cardiffnlp/twitter-roberta-base-sentiment-latest")
    return _sentiment_analyzer


def get_embedder():
    """
    Lazy-loads the Sentence Transformer embedding model.
    """
    global _embedder
    if _embedder is None:
        from sentence_transformers import SentenceTransformer
        logger.info("Loading SentenceTransformer model (sentence-transformers/all-MiniLM-L6-v2)...")
        _embedder = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
    return _embedder


# -------------------------------------------------------------------------
# 1. Language Detection
# -------------------------------------------------------------------------
def detect_language(text: str) -> str:
    """
    Detects language of the input text using langdetect.
    Falls back to 'en' on any failure or empty text.
    """
    if not text or not text.strip():
        return "en"

    try:
        from langdetect import detect
        # Strip URLs, tags, and numbers to make language detection cleaner
        clean_text = re.sub(r'http\S+|@\S+|#\S+|\d+', '', text).strip()
        if len(clean_text) < 3:
            return "en"
        return detect(clean_text)
    except Exception:
        return "en"


# -------------------------------------------------------------------------
# 2. Gibberish / Bot / Spam Check
# -------------------------------------------------------------------------
def is_gibberish(text: str) -> bool:
    """
    Evaluates if the text is spam, bot, or gibberish.
    Logic:
    - Text is shorter than 10 characters
    - Text contains more than 60% numbers or special characters
    - Text contains no common English words (simple dictionary check)
    - Text contains character or word repetition patterns (bot/spam)
    """
    if not text or not text.strip():
        return True

    text_stripped = text.strip()
    
    # Check 1: Short text length
    if len(text_stripped) < 10:
        return True

    # Check 2: Ratio of special characters/numbers to letters
    non_alpha = sum(1 for c in text_stripped if not c.isalpha() and not c.isspace())
    if non_alpha / len(text_stripped) > 0.6:
        return True

    # Extract words
    words = re.findall(r'[a-zA-Z]+', text_stripped.lower())
    if not words:
        return True

    # Check 3: Simple dictionary check (common terms in passport & general English)
    common_words = {
        "the", "be", "to", "of", "and", "a", "in", "that", "have", "i", "it", "for", "not", "on", "with", "he", "as",
        "you", "do", "at", "this", "but", "his", "by", "from", "they", "we", "say", "her", "she", "or", "an", "will",
        "my", "one", "all", "would", "there", "their", "what", "so", "up", "out", "if", "about", "who", "get", "which",
        "go", "me", "when", "make", "can", "like", "time", "no", "just", "him", "know", "take", "people", "into",
        "year", "your", "good", "some", "could", "them", "see", "other", "than", "then", "now", "look", "only", "come",
        "its", "over", "think", "also", "back", "after", "use", "two", "how", "our", "work", "first", "well", "way",
        "even", "new", "want", "because", "any", "these", "give", "day", "most", "us", "passport", "visa", "india",
        "appointment", "agent", "status", "renewal", "apply", "travel", "tatkal", "renew"
    }
    has_real_words = any(w in common_words for w in words)
    if not has_real_words:
        return True

    # Check 4: Repetitive word pattern (e.g. "hello hello hello hello")
    if len(words) > 3:
        counts = Counter(words)
        most_common, count = counts.most_common(1)[0]
        if count / len(words) > 0.5:
            return True

    # Check 5: Character repetition pattern (e.g. "aaaaa" or "vvvvvv")
    if re.search(r'(.)\1{4,}', text_stripped):
        return True

    return False


# -------------------------------------------------------------------------
# 3. zero-shot classification Category
# -------------------------------------------------------------------------
def categorise_post(text: str) -> str:
    """
    Uses facebook/bart-large-mnli zero-shot classification.
    Runs the HuggingFace candidate labels as requested:
    ["Passport Application", "Passport Renewal", "Appointments", "Tatkal Passport", "Visa", "Travel Issues", "Government Announcements", "Scams or Fraud", "News", "Personal Experiences"]
    
    CRITICAL: Maps output labels to our database check constraints (Application, Renewal, Appointments, Tatkal, Visa, Travel Issues, Government Announcements, Scams/Fraud, News, Personal Experiences).
    """
    if not text or not text.strip():
        return "News"

    try:
        classifier = get_classifier()
        candidate_labels = [
            "Passport Application", "Passport Renewal", "Appointments", 
            "Tatkal Passport", "Visa", "Travel Issues", 
            "Government Announcements", "Scams or Fraud", "News", "Personal Experiences"
        ]
        
        result = classifier(text[:1024], candidate_labels) # Slice input to prevent context overflows
        top_label = result["labels"][0]

        # Map back to database check constraint strings
        mapping = {
            "Passport Application": "Application",
            "Passport Renewal": "Renewal",
            "Appointments": "Appointments",
            "Tatkal Passport": "Tatkal",
            "Visa": "Visa",
            "Travel Issues": "Travel Issues",
            "Government Announcements": "Government Announcements",
            "Scams or Fraud": "Scams/Fraud",
            "News": "News",
            "Personal Experiences": "Personal Experiences"
        }
        return mapping.get(top_label, "News")
    except Exception as e:
        logger.error(f"Zero-shot classification failed: {e}")
        return "News"


# -------------------------------------------------------------------------
# 4. Sentiment Analysis
# -------------------------------------------------------------------------
def analyse_sentiment(text: str) -> str:
    """
    Uses cardiffnlp/twitter-roberta-base-sentiment-latest pipeline.
    Returns "positive", "negative", or "neutral".
    """
    if not text or not text.strip():
        return "neutral"

    try:
        analyzer = get_sentiment_analyzer()
        # Cardiff RoBERTa has a 512 token limit (slice text safe boundaries)
        result = analyzer(text[:512])[0]
        label = result["label"].lower()
        
        if "positive" in label or "label_2" in label:
            return "positive"
        elif "negative" in label or "label_0" in label:
            return "negative"
        else:
            return "neutral"
    except Exception as e:
        logger.error(f"Sentiment analysis failed: {e}")
        return "neutral"


# -------------------------------------------------------------------------
# 5. Gemini AI Summary
# -------------------------------------------------------------------------
def generate_summary(text: str) -> str:
    if not text or len(text.strip()) == 0:
        return "No content available."
    sentences = text.replace('\n', ' ').split('. ')
    summary = sentences[0] if sentences else text
    words = summary.split()
    if len(words) > 30:
        summary = ' '.join(words[:30]) + '...'
    return summary.strip()


# -------------------------------------------------------------------------
# 6. DBSCAN Embedding Clustering & Supabase Registration
# -------------------------------------------------------------------------
async def _register_cluster_in_supabase(cluster_id: str, label: str, count: int):
    """
    Helper to register a generated DBSCAN cluster in Supabase 'clusters' table.
    Necessary to preserve foreign key integrity on the 'posts.cluster_id' field.
    """
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        return

    url = f"{SUPABASE_URL.rstrip('/')}/rest/v1/clusters"
    headers = {
        "apikey": SUPABASE_SERVICE_ROLE_KEY,
        "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates" # Merge / Upsert duplicate keys
    }
    payload = {
        "id": cluster_id,
        "label": label,
        "post_count": count
    }

    try:
        # Enforce SSL verification for Supabase cluster registration
        async with httpx.AsyncClient(verify=True) as client:
            response = await client.post(url, headers=headers, json=[payload], timeout=10.0)
            if response.status_code not in (200, 201):
                logger.error(f"Failed to register cluster in Supabase: Status {response.status_code}, {response.text}")
    except Exception as e:
        logger.error(f"Exception raised registering cluster: {e}")


async def cluster_posts(posts: list[dict]) -> list[dict]:
    """
    Runs DBSCAN clustering on posts content.
    Generates embeddings using sentence-transformers/all-MiniLM-L6-v2.
    Builds cluster labels from top common terms (excluding stopwords),
    registers the created clusters in Supabase to satisfy FK requirements,
    and returns posts updated with their assigned cluster_id.
    """
    # Guard case: DBSCAN requires at least 2 samples to cluster
    valid_posts = [p for p in posts if p.get("content") and not p.get("is_gibberish", False)]
    if len(valid_posts) < 2:
        logger.warning("Fewer than 2 valid posts found. Skipping DBSCAN clustering.")
        for p in posts:
            p["cluster_id"] = None
        return posts

    try:
        embedder = get_embedder()
        contents = [p["content"] for p in valid_posts]
        
        # 1. Generate Embeddings
        logger.info(f"Generating embeddings for {len(contents)} posts...")
        embeddings = embedder.encode(contents, show_progress_bar=False)
        
        # 2. Run DBSCAN with Cosine Distance
        from sklearn.cluster import DBSCAN
        db = DBSCAN(eps=0.4, min_samples=2, metric="cosine")
        db.fit(embeddings)
        labels = db.labels_
        
        # 3. Create Cluster Labels & Map IDs
        unique_labels = set(labels)
        cluster_uuid_map = {}
        
        # Stopwords to filter out when extracting top words for cluster labels
        stopwords = {
            "the", "and", "a", "of", "to", "in", "for", "on", "with", "at", "by", "from", "this", "that", "it", "is",
            "are", "was", "were", "or", "but", "an", "as", "passport", "passports", "visa", "visas", "india", "indian",
            "scraping", "post", "posts", "my", "your", "our", "their", "will", "would", "how", "what", "who", "they", "we"
        }

        for label_idx in unique_labels:
            if label_idx == -1:
                # DBSCAN label -1 means Noise, which has no cluster
                continue
                
            # Gather all posts in this cluster
            indices = [i for i, lbl in enumerate(labels) if lbl == label_idx]
            cluster_posts_list = [valid_posts[i] for i in indices]
            
            # Extract common terms
            cluster_text = " ".join([p["content"] for p in cluster_posts_list]).lower()
            words = re.findall(r'[a-zA-Z]+', cluster_text)
            filtered_words = [w for w in words if w not in stopwords and len(w) > 2]
            
            # Determine Top 3 most frequent words
            top_words = [w[0] for w in Counter(filtered_words).most_common(3)]
            cluster_label = ", ".join(top_words).title() if top_words else "General Discussion"
            
            # Generate UUID for this cluster and register it in the database
            c_uuid = str(uuid.uuid4())
            cluster_uuid_map[label_idx] = c_uuid
            
            logger.info(f"Generated Cluster {label_idx} -> Label: '{cluster_label}' (Count: {len(cluster_posts_list)})")
            await _register_cluster_in_supabase(c_uuid, cluster_label, len(cluster_posts_list))

        # 4. Fill cluster_id in posts
        valid_post_index = 0
        for p in posts:
            if p.get("content") and not p.get("is_gibberish", False):
                label_idx = labels[valid_post_index]
                p["cluster_id"] = cluster_uuid_map.get(label_idx, None)
                valid_post_index += 1
            else:
                p["cluster_id"] = None
                
    except Exception as e:
        logger.error(f"Clustering algorithm failed: {e}")
        # Gracefully assign None to all posts on error to remain resilient
        for p in posts:
            p["cluster_id"] = None

    return posts


# -------------------------------------------------------------------------
# 7. Orchestrate NLP pipeline on single post
# -------------------------------------------------------------------------
def process_post(post: dict) -> dict:
    """
    Orchestrates the entire NLP pipeline sequentially on a single post dict.
    Returns the enriched post dict ready to save to the database.
    """
    content = post.get("content", "")
    
    # 1. Detect language
    post["language"] = detect_language(content)
    
    # 2. Check for Gibberish/Spam
    is_spam = is_gibberish(content)
    post["is_gibberish"] = is_spam
    
    if is_spam:
        # If spam, avoid spending time or API cost on downstream NLP tasks
        post["category"] = "News"
        post["sentiment"] = "neutral"
        post["summary"] = content[:100] + "..." if len(content) > 100 else content
    else:
        # 3. Categorize Category
        post["category"] = categorise_post(content)
        
        # 4. Analyze Sentiment
        post["sentiment"] = analyse_sentiment(content)
        
        # 5. Generate AI Summary
        post["summary"] = generate_summary(content)
        
    return post
