FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*
COPY --from=template_management / /tmp/template_management
COPY --from=llm / /tmp/llm
COPY pyproject.toml .
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu
RUN python -c "import tomllib; print(*tomllib.load(open('pyproject.toml','rb'))['project']['dependencies'], sep='\n')" > /tmp/requirements && pip install --no-cache-dir /tmp/llm /tmp/template_management -r /tmp/requirements
COPY src src
ADD --checksum=sha256:7783d40db0a9a09a6c8bdd35bc707132b1308d6ad03e03e5ec174b8c14ca0920 https://huggingface.co/metrika-labs/PP-OCRv6_medium_rec_cyrillic_onnx/resolve/b09712c1961d0aaccf14b1ed93506910e943aaeb/inference.onnx /opt/ocr/cyrillic.onnx
ENV OCR_MODEL_PATH=/opt/ocr/cyrillic.onnx
RUN --mount=type=bind,source=tests/fixtures/cyrillic_group.png,target=/tmp/cyrillic_group.png \
    pip install --no-deps . && python -c "from pathlib import Path; from document_recognizer.ocr.line_recognition import recognize_lines; lines = recognize_lines(Path('/tmp/cyrillic_group.png').read_bytes()); assert ' '.join(line.text for line in lines) == 'Учебная группа ИВТ-21-2', lines"
CMD ["uvicorn", "document_recognizer.api:app", "--host", "0.0.0.0", "--port", "8000"]
