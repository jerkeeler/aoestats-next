FROM python:3.11-slim-bookworm
RUN pip install --no-cache-dir uv==0.10.4
WORKDIR /app
RUN install -d -m 0755 -o 10001 -g 10001 /exports
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY alembic.ini ./
COPY migrations/ migrations/
COPY aoestats/ aoestats/
COPY scripts/ scripts/
ENV PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
CMD ["/app/.venv/bin/python","-m","aoestats.workers.collector"]
