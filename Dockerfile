FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.txt requirements-production.txt ./
RUN pip install -r requirements-production.txt && groupadd --system pashudhan && useradd --system --gid pashudhan --home-dir /app pashudhan
COPY --chown=pashudhan:pashudhan . .
RUN mkdir -p /data/media /app/collected-static && chown -R pashudhan:pashudhan /data /app/collected-static
USER pashudhan
ENV DEBUG=0 DATABASE_PATH=/data/db.sqlite3 MEDIA_ROOT=/data/media STATIC_ROOT=/app/collected-static
EXPOSE 8000
CMD ["sh", "-c", "python manage.py collectstatic --noinput && exec gunicorn --workers 3 --bind 0.0.0.0:8000 --timeout 60 config.wsgi:application"]
