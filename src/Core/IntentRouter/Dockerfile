FROM python:3.12-slim
WORKDIR /app
COPY --from=settings / /tmp/settings
COPY --from=llm / /tmp/llm
COPY pyproject.toml .
COPY src ./src
RUN pip install --no-cache-dir /tmp/settings /tmp/llm .
CMD ["uvicorn", "intent_router.runtime:app", "--host", "0.0.0.0", "--port", "8000"]
