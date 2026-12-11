FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml .
COPY src ./src
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu
RUN pip install --no-cache-dir ".[api]"
CMD ["uvicorn", "template_management.api:app", "--host", "0.0.0.0", "--port", "8000"]
