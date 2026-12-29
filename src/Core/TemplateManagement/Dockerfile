FROM python:3.12-slim
WORKDIR /app
COPY --from=settings / /tmp/settings
COPY --from=template_contracts / /tmp/template_contracts
COPY pyproject.toml .
COPY src ./src
COPY --from=llm / /tmp/llm
RUN pip install --no-cache-dir /tmp/settings /tmp/llm /tmp/template_contracts ".[api]"
CMD ["uvicorn", "template_management.api:app", "--host", "0.0.0.0", "--port", "8000"]
