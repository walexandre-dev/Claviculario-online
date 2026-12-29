FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 FLASK_APP=run.py

WORKDIR /srv/claviculario

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN useradd --system --uid 10001 app && mkdir -p instance && chown app instance
USER app

EXPOSE 8000

# Um único worker com threads: o rate limit fica em memória e, com vários
# processos, cada um contaria separado. Para escalar, aponte
# RATELIMIT_STORAGE_URI para um Redis antes de aumentar os workers.
CMD ["sh", "-c", "flask db upgrade && exec gunicorn --bind 0.0.0.0:8000 --workers 1 --threads 8 --access-logfile - run:app"]
