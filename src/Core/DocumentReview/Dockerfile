FROM python:3.12-slim
WORKDIR /app
COPY --from=settings / /tmp/settings
COPY pyproject.toml .
COPY src src
COPY certs certs
COPY --from=messaging /rabbitmq.py /app/
COPY --from=llm /src /app/llm
COPY --from=template_contracts / /tmp/template_contracts
RUN pip install --no-cache-dir /tmp/settings /tmp/template_contracts .
CMD ["python", "-m", "document_review.main"]
