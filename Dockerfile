# Levi — scripture beating heart. One HTTP door, scripture only.
FROM python:3.13-slim

WORKDIR /app
COPY levi_engine ./levi_engine
COPY bin ./bin

ENV PYTHONUNBUFFERED=1 \
    LEVI_DB_PATH=/data/levi.db

# The brain is a volume: docker run -v /path/to/levi.db:/data/levi.db:ro
EXPOSE 8777

HEALTHCHECK --interval=60s --timeout=10s \
  CMD python3 -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8777/health', timeout=5)" || exit 1

CMD ["python3", "-m", "levi_engine.api", "--host", "0.0.0.0", "--port", "8777"]
