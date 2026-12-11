FROM python:3.12-slim AS generator
WORKDIR /app
COPY --from=template_management / /tmp/template_management
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu
RUN pip install --no-cache-dir /tmp/template_management
COPY pyproject.toml README.md ./
RUN python -c "import tomllib; p=tomllib.load(open('pyproject.toml','rb'))['project']; print(*p['dependencies'], *p['optional-dependencies']['api'], sep='\n')" > /tmp/requirements && pip install --no-cache-dir -r /tmp/requirements
COPY src src
RUN pip install --no-deps .
COPY --from=llm /src /app/llm
CMD ["uvicorn","document_generator.api:app","--host","0.0.0.0","--port","8000"]

FROM generator AS standalone
