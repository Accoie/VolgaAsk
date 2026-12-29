FROM python:3.12-slim AS generator
WORKDIR /app
COPY --from=settings / /tmp/settings
COPY --from=template_contracts / /tmp/template_contracts
COPY --from=llm / /tmp/llm
RUN pip install --no-cache-dir /tmp/settings /tmp/llm /tmp/template_contracts
COPY pyproject.toml README.md ./
RUN python -c "import tomllib; p=tomllib.load(open('pyproject.toml','rb'))['project']; print(*p['dependencies'], *p['optional-dependencies']['api'], sep='\n')" > /tmp/requirements && pip install --no-cache-dir -r /tmp/requirements
COPY src src
RUN pip install --no-deps .
CMD ["uvicorn","document_generator.api:app","--host","0.0.0.0","--port","8000"]

FROM generator AS standalone
