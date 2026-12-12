FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml .
COPY src src
COPY certs certs
COPY --from=llm /src /app/llm
RUN pip install --no-cache-dir .
CMD ["python", "-m", "document_review.main"]
