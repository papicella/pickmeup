# Prego Cafe for Google Cloud Run.
# The SQLite database lives in /app/data and is continuously copied to a Cloud Storage
# bucket by Litestream, then restored on start-up, so orders and users survive restarts
# and redeploys (Cloud Run's own disk is temporary).
FROM litestream/litestream:0.3.13 AS litestream

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PREGO_DATA_DIR=/app/data
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --from=litestream /usr/local/bin/litestream /usr/local/bin/litestream
COPY app.py menu.py menu_loader.py prices.py loyalty.py trial.py ./
COPY templates ./templates
COPY shops ./shops
COPY static ./static
COPY deploy/container-start.sh /app/container-start.sh
RUN chmod +x /app/container-start.sh && mkdir -p /app/data
# Cloud Run supplies $PORT (8080). One worker: SQLite has a single writer.
CMD ["/app/container-start.sh"]
