FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 AGENT_ENV=production

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy only what the agent needs at runtime (never .env — see .dockerignore)
COPY agent.py config.py knowledge.py state.py prompts.py ./
COPY context ./context

RUN useradd --create-home appuser \
    && mkdir -p transcripts \
    && chown -R appuser:appuser /app
USER appuser

# Download VAD and other model files at build time so the first call is not slow.
RUN python agent.py download-files

CMD ["python", "agent.py", "start"]
