# Google Flights scraper: fast-flights builds the URL, Playwright/Chromium reads the result cards.
# Built and run automatically by tools/search (tagged by this file's hash).
FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 && rm -rf /var/lib/apt/lists/* \
 && pip install --no-cache-dir "fast-flights==3.1.0" typing_extensions "playwright==1.65.3" \
 && python -m playwright install --with-deps chromium \
 && chmod -R a+rX /ms-playwright
