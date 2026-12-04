FROM python:3.12-slim AS generator
RUN apt-get update && apt-get install -y --no-install-recommends \
    libreoffice-writer fonts-liberation fonts-crosextra-carlito fonts-crosextra-caladea \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml README.md ./
RUN python -c "import tomllib; p=tomllib.load(open('pyproject.toml','rb'))['project']; print(*p['dependencies'], *p['optional-dependencies']['api'], sep='\n')" > /tmp/requirements && pip install --no-cache-dir -r /tmp/requirements
COPY src src
COPY document_templates document_templates
RUN pip install --no-deps .
COPY --from=llm /src /app/llm
CMD ["uvicorn","document_generator.api:app","--host","0.0.0.0","--port","8000"]

FROM generator AS chat_runtime
COPY --from=intent_routing /src /app/intent_routing
CMD ["uvicorn","intent_routing.runtime:app","--host","0.0.0.0","--port","8000"]

FROM generator AS standalone
