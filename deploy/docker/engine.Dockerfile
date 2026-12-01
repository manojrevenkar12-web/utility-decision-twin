# Engine API: Python, no outbound network needed at runtime.
FROM python:3.12-slim AS build
WORKDIR /src
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir build && python -m build --wheel --outdir /wheels

FROM python:3.12-slim
RUN useradd --uid 10001 --create-home udt
COPY --from=build /wheels /wheels
RUN pip install --no-cache-dir /wheels/*.whl && rm -rf /wheels
WORKDIR /app
COPY config ./config
COPY reports/snapshot.json ./data/snapshot.json
ENV UDT_SNAPSHOT=/app/data/snapshot.json UDT_HOST=0.0.0.0 UDT_PORT=8700 UDT_CONFIG=/app/config
USER 10001
EXPOSE 8700
CMD ["udt", "serve"]
