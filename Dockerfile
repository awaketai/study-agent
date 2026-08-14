# 编程学习伴读 Agent — runtime image.
# Slim Python image; only copies runtime source + versioned prompt artifacts.
FROM python:3.12-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    STUDY_AGENT_DATA_DIR=/data

WORKDIR /app

# Install dependencies first (better layer caching).
COPY pyproject.toml ./
COPY src/ ./src/

# Install the package (src layout, console script: study-agent).
RUN pip install --no-cache-dir .

# Runtime artifacts: versioned prompt templates loaded by the assembler.
COPY prompts/ ./prompts/

# Per-user long-term memory (FAISS indexes + metadata). Mount as a volume.
RUN mkdir -p /data
VOLUME ["/data"]

ENTRYPOINT ["study-agent"]
CMD ["--user", "local"]
