import os
import asyncio
import logging
import urllib.parse
import httpx
from deep_translator import GoogleTranslator

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("translator")

# Load environment variables
SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")


async def check_supabase_cache(text: str) -> dict | None:
    """
    Checks the Supabase 'posts' database table for any existing translations of the exact same text.
    Optimized with length-checking to prevent HTTP 414 (URI Too Long) errors for very long posts.
    """
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY or not text or not text.strip():
        return None

    stripped_text = text.strip()

    # Safety Guard: If text is extremely long, do not query via URL parameter to avoid HTTP 414 errors.
    if len(stripped_text) > 500:
        logger.info("Post content is too long (>500 chars) for URL-based cache check. Proceeding directly to translation.")
        return None

    url = f"{SUPABASE_URL.rstrip('/')}/rest/v1/posts"
    headers = {
        "apikey": SUPABASE_SERVICE_ROLE_KEY,
        "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
        "Content-Type": "application/json"
    }
    params = {
        "content": f"eq.{stripped_text}",
        "select": "content_translated",
        "limit": 1
    }

    try:
        # Enforce SSL verification for Supabase cache checking
        async with httpx.AsyncClient(verify=True) as client:
            response = await client.get(url, headers=headers, params=params, timeout=8.0)
            if response.status_code == 200:
                data = response.json()
                if data and isinstance(data, list) and len(data) > 0:
                    cached = data[0].get("content_translated")
                    # If we found a populated translation dictionary, reuse it!
                    if cached and isinstance(cached, dict) and len(cached) > 0:
                        logger.info("Translation cache HIT! Reusing existing translations from Supabase posts.")
                        return cached
    except Exception as e:
        logger.error(f"Error checking translation cache in Supabase: {e}")
    
    return None


async def _translate_single_language(text: str, lang: str) -> str:
    """
    Performs synchronous Google translation inside a background thread to prevent blocking the event loop.
    Returns the translated string or an empty string on failure.
    """
    try:
        # Delegate synchronous translation task to a background thread to run concurrently
        translation = await asyncio.to_thread(
            lambda: GoogleTranslator(source="auto", target=lang).translate(text)
        )
        return translation or ""
    except Exception as e:
        logger.warning(f"Failed to translate text to '{lang}': {e}")
        return ""


async def translate_post(text: str, target_languages: list[str]) -> dict:
    """
    Translates input text into all specified target languages concurrently.
    Checks Supabase database cache first to prevent redundant API queries.
    Stores empty string for any individual translation failures to ensure robustness.
    """
    if not text or not text.strip():
        return {lang: "" for lang in target_languages}

    if not target_languages:
        return {}

    # 1. Check Supabase Cache First
    cached_translations = await check_supabase_cache(text)
    if cached_translations:
        # Check if the cache contains all the target languages we need
        # If it has at least some translations, we can merge or use them directly
        all_present = all(lang in cached_translations for lang in target_languages)
        if all_present:
            return cached_translations

    # 2. Cache Miss: Translate Concurrently
    logger.info(f"Translation cache MISS. Performing concurrent translations to {len(target_languages)} languages...")
    
    tasks = [
        _translate_single_language(text, lang) 
        for lang in target_languages
    ]
    
    # Run all translations concurrently
    translated_texts = await asyncio.gather(*tasks)
    
    # Map languages to results
    result_dict = dict(zip(target_languages, translated_texts))
    
    return result_dict
