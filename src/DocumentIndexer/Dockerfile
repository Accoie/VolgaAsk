FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONPATH=/worker/src PIP_NO_CACHE_DIR=1
WORKDIR /worker
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 libglib2.0-0 libgl1 libtesseract5 \
    tesseract-ocr-rus tesseract-ocr-eng tesseract-ocr-osd && rm -rf /var/lib/apt/lists/*
ENV TESSDATA_PREFIX=/usr/share/tesseract-ocr/5/tessdata
COPY --from=ghcr.io/astral-sh/uv:0.8.22 /uv /usr/local/bin/uv
RUN --mount=type=cache,target=/root/.cache/uv uv pip install --system torch torchvision --index-url https://download.pytorch.org/whl/cpu
COPY pyproject.toml .
RUN --mount=type=cache,target=/root/.cache/uv uv pip install --system -r pyproject.toml
COPY src ./src
COPY --from=llm /src /worker/src/llm
CMD ["python","/worker/src/main.py"]
