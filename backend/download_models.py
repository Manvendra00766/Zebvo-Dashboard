import os
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("model_downloader")

def pre_download_models():
    logger.info("Starting Hugging Face pre-download script...")

    # Set HF cache directory inside /code/.cache to keep it inside the container
    os.environ["HF_HOME"] = "/code/.cache/huggingface"

    try:
        from transformers import pipeline
        logger.info("Downloading facebook/bart-large-mnli zero-shot model...")
        pipeline("zero-shot-classification", model="facebook/bart-large-mnli")

        logger.info("Downloading cardiffnlp/twitter-roberta-base-sentiment-latest sentiment model...")
        pipeline("sentiment-analysis", model="cardiffnlp/twitter-roberta-base-sentiment-latest")

        from sentence_transformers import SentenceTransformer
        logger.info("Downloading sentence-transformers/all-MiniLM-L6-v2 embeddings model...")
        SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")

        logger.info("✅ All Hugging Face models downloaded and cached successfully!")
    except Exception as e:
        logger.error(f"❌ Failed to pre-download models: {e}")
        raise e

if __name__ == "__main__":
    pre_download_models()
