FROM python:3.12-slim

WORKDIR /app
COPY mcp_server.py pyproject.toml README.md /app/
RUN pip install --no-cache-dir .

ENTRYPOINT ["archrefine-blender-mcp"]
