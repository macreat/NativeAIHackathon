FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir . && useradd --system --uid 10001 prooffetch
USER prooffetch
ENV PROOFFETCH_HOST=0.0.0.0 PROOFFETCH_PORT=8765
EXPOSE 8765
CMD ["prooffetch", "--http"]
