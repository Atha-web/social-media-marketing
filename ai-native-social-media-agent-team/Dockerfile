FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /srv
COPY pyproject.toml ./
COPY app ./app
RUN pip install .
COPY owner ./owner
COPY brand-os ./brand-os
COPY .claude/agents ./.claude/agents
ENV KNOWLEDGE_DIR=/srv
RUN useradd -m app && chown -R app /srv
USER app
EXPOSE 8000
# One replica only: the in-process scheduler runs the publisher and signal pollers.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
