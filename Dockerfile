FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY analytics.py connectors.py dashboard_html.py database.py dixon_coles.py \
     featured_match_tracker.py ingest_indonesia.py main.py match_ingestion.py \
     real_fixtures_fetcher.py seed_data.py tactical_engine.py ./
COPY data ./data
COPY static ./static

# Compatible with both root hosts (Render/Railway) and non-root UID 1000 hosts (Hugging Face Spaces)
RUN useradd -m -u 1000 appuser \
    && chown -R appuser:appuser /app \
    && chmod -R u+rwX,g+rwX /app

USER appuser

EXPOSE 8000

CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}"]
