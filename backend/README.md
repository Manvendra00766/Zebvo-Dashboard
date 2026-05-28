---
title: Social Media Scraper Backend
emoji: 🐍
colorFrom: indigo
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
---

# Zebvo Passport Dashboard - FastAPI Backend

This is the FastAPI backend service for the Zebvo Passport Dashboard, hosted as a Docker container on Hugging Face Spaces.

## Features
- Scrapes data from Google News and YouTube APIs.
- Processes posts using zero-shot classification, RoBERTa sentiment analysis, and DBSCAN topic clustering.
- Saves raw and enriched data to Supabase.
- Serves endpoints for dashboard stats, search, exports (CSV/PDF), and manual scraping triggers.
