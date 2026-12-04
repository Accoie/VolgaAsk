FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml .
COPY src src
COPY certs certs
COPY --from=llm /src /app/llm
RUN pip install --no-cache-dir '.[api]'
CMD ["uvicorn","document_review.api:app","--host","0.0.0.0","--port","8000"]
