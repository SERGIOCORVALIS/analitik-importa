FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

COPY pyproject.toml README.md ./
COPY src ./src
COPY landing ./landing
COPY scripts ./scripts
COPY assets ./assets

RUN pip install --no-cache-dir -e . "psycopg[binary,pool]>=3.2"

EXPOSE 8501 8502
CMD ["python", "scripts/landing_server.py", "--host", "0.0.0.0", "--port", "8501"]
