# 빌드 컨텍스트: 리포지토리 루트 (docker build -f backend/Dockerfile .)
FROM python:3.12-slim AS build
RUN pip install --no-cache-dir uv
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project      # pipeline 선택 의존성 제외
COPY backend/skkey ./skkey

FROM python:3.12-slim
WORKDIR /app
COPY --from=build /app /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONPATH=/app
RUN useradd --create-home --uid 10001 skkey
USER skkey
EXPOSE 8000
CMD ["sh", "-c", "uvicorn skkey.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --proxy-headers"]
