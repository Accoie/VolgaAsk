FROM python:3.12-slim
WORKDIR /app
RUN pip install "pydantic-settings>=2.7,<3" --no-cache-dir "fastapi>=0.115,<1" "uvicorn>=0.30,<1" "requests>=2.32,<3" "beautifulsoup4>=4.12,<5" "sqlalchemy>=2,<3" "psycopg[binary]>=3.2,<4"
COPY --from=knowledge_database /knowledge_database.py /app/src/
COPY src ./src
CMD ["python", "-m", "uvicorn", "api:app", "--app-dir", "src", "--host", "0.0.0.0", "--port", "8000"]
