FROM python:3.12-slim
WORKDIR /app
# Named here because pyproject.toml has no package layout for `pip install .`.
RUN pip install --no-cache-dir fastapi uvicorn
COPY contracts.py ./
COPY analysis analysis
COPY query query
COPY ingest ingest
COPY api api
COPY web web
COPY eval eval
# The index is built offline and mounted at run time, never baked into the image.
# Add `COPY index index` when the on-disk reader is wired in.
USER nobody
EXPOSE 8000
# --no-access-log: the default access log would record query text.
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
