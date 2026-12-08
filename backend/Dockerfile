FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    AGENT_ENT_ENV=production \
    AGENT_ENT_DATABASE_URL=sqlite:////data/agent-ent.db \
    AGENT_ENT_SHELL_ENABLED=false \
    AGENT_ENT_UPLOAD_DIR=/data/uploads \
    AGENT_ENT_SKILL_SCAN_ROOT=/data/skills

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir uv==0.13.13 \
    && uv pip install --system --no-cache --requirement requirements.txt
COPY app ./app

RUN mkdir -p /data/uploads /data/skills
VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).read()"

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
