FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml .
COPY src ./src
COPY --from=llm / /tmp/llm
RUN pip install --no-cache-dir /tmp/llm ".[api]"
CMD ["uvicorn", "template_management.api:app", "--host", "0.0.0.0", "--port", "8000"]
