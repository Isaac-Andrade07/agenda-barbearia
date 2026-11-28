# Imagem da API (usada no docker-compose e no deploy)
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app
COPY alembic ./alembic
COPY alembic.ini .

# Roda sem privilégios de root
RUN useradd --create-home api && chown -R api /app
USER api

EXPOSE 8000
# Aplica as migrações do banco e sobe a API. A porta vem de $PORT (Render) ou 8000.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
