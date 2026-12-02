FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md alembic.ini ./
COPY src ./src
COPY alembic ./alembic
COPY mocks ./mocks
COPY tests ./tests
RUN pip install --no-cache-dir "fastapi>=0.110" "uvicorn>=0.27" "sqlalchemy>=2.0" \
    "alembic>=1.13" "psycopg[binary]>=3.1" "httpx>=0.26" "pytest>=8" \
    && pip install --no-cache-dir -e .

ENV DATABASE_URL=postgresql://postgres:postgres@postgres:5432/academy_e2e_2103
CMD ["python", "-m", "pytest", "-q", "tests/integration/"]
