FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy

RUN pip install --no-cache-dir uv

WORKDIR /app
COPY . /app
RUN uv sync --frozen --extra dev 2>/dev/null || uv sync --extra dev

ENV PYTHONPATH=/app/src
ENTRYPOINT ["uv", "run", "python", "-m", "bmw_scout"]
