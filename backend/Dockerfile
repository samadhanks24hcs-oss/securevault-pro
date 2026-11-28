# UNTESTED under Docker (not available when this was written). Each step mirrors a command that was run and verified
# directly: pip install, alembic upgrade head, uvicorn with these flags. See docs/deployment.md.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt requirements-postgres.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements-postgres.txt
COPY alembic.ini main.py ./
COPY app ./app
COPY migrations ./migrations
RUN useradd --system --uid 10001 --no-create-home app
USER app
EXPOSE 8000
# Migrations run on start-up; the API refuses to start if the production settings are unsafe.
# --forwarded-allow-ips '*' is acceptable ONLY because port 8000 is not published: the sole client is the web container,
# whose nginx overwrites X-Forwarded-For. If you publish this port, restrict it to your proxy's address.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips '*' --no-server-header"]
