FROM python:3.12-slim AS torch-base
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
COPY --from=ghcr.io/astral-sh/uv:0.8.22 /uv /usr/local/bin/uv
RUN --mount=type=cache,target=/root/.cache/uv uv pip install --system torch torchvision --index-url https://download.pytorch.org/whl/cpu

FROM torch-base AS embeddings
WORKDIR /app
COPY --from=settings / /tmp/settings
COPY pyproject.toml .
RUN --mount=type=cache,target=/root/.cache/uv uv pip install --system /tmp/settings -r pyproject.toml
COPY --from=llm /src/embeddings.py /src/hf_inference.py /app/llm/
COPY src ./src
CMD ["uvicorn", "src.api:app", "--host", "0.0.0.0", "--port", "8000"]

FROM torch-base AS rag
ENV PYTHONPATH=/app/src
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 libglib2.0-0 libgl1 && rm -rf /var/lib/apt/lists/*
COPY --from=settings / /tmp/settings
COPY pyproject.toml .
RUN --mount=type=cache,target=/root/.cache/uv uv pip install --system /tmp/settings -r pyproject.toml
COPY src ./src
COPY --from=llm /src /app/src/llm
COPY --from=knowledge_database /knowledge_database.py /app/src/
CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8000"]

FROM torch-base AS indexer
ENV PYTHONPATH=/worker/src
WORKDIR /worker
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 libglib2.0-0 libgl1 libtesseract5 \
    tesseract-ocr-rus tesseract-ocr-eng tesseract-ocr-osd && rm -rf /var/lib/apt/lists/*
ENV TESSDATA_PREFIX=/usr/share/tesseract-ocr/5/tessdata
COPY --from=settings / /tmp/settings
COPY pyproject.toml .
RUN --mount=type=cache,target=/root/.cache/uv uv pip install --system /tmp/settings -r pyproject.toml
COPY src ./src
COPY --from=messaging /rabbitmq.py /worker/src/
COPY --from=llm /src /worker/src/llm
COPY --from=knowledge_database /knowledge_database.py /worker/src/
CMD ["python","/worker/src/main.py"]
