FROM python:3.12-slim

WORKDIR /srv

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

RUN addgroup --system appuser \
    && adduser --system --ingroup appuser --no-create-home appuser \
    && mkdir -p /data \
    && chown -R appuser:appuser /srv /data

USER appuser

HEALTHCHECK --interval=60s --timeout=10s --start-period=15s --retries=3 \
    CMD python -c "import os, sqlite3; con = sqlite3.connect(os.environ.get('DB_PATH', '/data/funda-koop.sqlite3')); con.execute('SELECT 1'); con.close()"

CMD ["python", "-u", "-m", "app.runner_main"]
