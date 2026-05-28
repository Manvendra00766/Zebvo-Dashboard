# Use Python 3.10 slim image
FROM python:3.10-slim

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV HF_HOME=/code/.cache/huggingface

# Set working directory inside container
WORKDIR /code

# Install system dependencies needed for compiling Python packages and building libraries
RUN apt-get update && apt-get install -y \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install dependencies
COPY ./requirements.txt /code/requirements.txt
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r /code/requirements.txt

# Copy download_models.py to pre-cache ML models during docker build
COPY ./download_models.py /code/download_models.py
RUN python /code/download_models.py

# Copy the rest of the application code
COPY . /code

# Change permissions of cached directory so Hugging Face Spaces can read/write to it if needed
RUN mkdir -p /code/.cache && chmod -R 777 /code/.cache

# Expose port 7860 (Hugging Face Spaces runs on port 7860 by default)
EXPOSE 7860

# Start FastAPI using Uvicorn
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "7860"]
